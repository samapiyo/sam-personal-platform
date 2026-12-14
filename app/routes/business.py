from decimal import Decimal, InvalidOperation

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    jsonify,
    current_app,
    abort,
)
from flask_login import login_required, current_user

from ..extensions import db, csrf
from ..mpesa import initiate_stk_push, normalize_phone
from ..models import Product, Order, OrderItem, Activity, MpesaPayment


business_bp = Blueprint(
    "business",
    __name__,
    url_prefix="/business",
)


def _whole_shilling_price(value):
    """
    Return a valid positive whole-shilling price as Decimal.
    Return None when the price is invalid.
    """
    try:
        price = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return None

    if (
        not price.is_finite()
        or price <= 0
        or price != price.to_integral_value()
    ):
        return None

    return price


def _cart():
    return session.get("cart", {})


def _save_cart(cart):
    session["cart"] = cart
    session.modified = True


def _cart_products():
    cart = _cart()

    if not cart:
        return [], Decimal("0.00")

    ids = []

    for key in cart:
        try:
            ids.append(int(key))
        except (ValueError, TypeError):
            continue

    products = (
        Product.query
        .filter(
            Product.id.in_(ids),
            Product.is_active.is_(True),
        )
        .all()
        if ids
        else []
    )

    by_id = {
        str(product.id): product
        for product in products
    }

    items = []
    total = Decimal("0.00")
    cleaned = {}

    for key, quantity in cart.items():
        product = by_id.get(str(key))

        if not product or product.stock <= 0:
            continue

        try:
            quantity = max(1, int(quantity))
        except (TypeError, ValueError):
            continue

        quantity = min(quantity, product.stock)

        cleaned[str(product.id)] = quantity

        try:
            price = Decimal(str(product.price))
            subtotal = price * quantity
        except (InvalidOperation, TypeError, ValueError):
            subtotal = Decimal("0.00")

        total += subtotal

        items.append(
            {
                "product": product,
                "quantity": quantity,
                "subtotal": subtotal,
            }
        )

    if cleaned != cart:
        _save_cart(cleaned)

    return items, total


def record(action):
    db.session.add(
        Activity(
            user_id=(
                current_user.id
                if current_user.is_authenticated
                else None
            ),
            action=action,
            path=request.path,
            ip_address=request.remote_addr,
            user_agent=request.headers.get(
                "User-Agent",
                "",
            )[:500],
        )
    )

    db.session.commit()


@business_bp.route("/")
def index():
    products = (
        Product.query
        .filter_by(is_active=True)
        .order_by(Product.created_at.desc())
        .all()
    )

    categories = [
        row[0]
        for row in (
            db.session
            .query(Product.category)
            .filter(Product.is_active.is_(True))
            .distinct()
            .order_by(Product.category)
            .all()
        )
        if row[0]
    ]

    selected_category = (
        request.args.get("category", "").strip()
    )

    if selected_category:
        products = [
            product
            for product in products
            if product.category == selected_category
        ]

    return render_template(
        "business/index.html",
        products=products,
        categories=categories,
        selected_category=selected_category,
    )


@business_bp.route("/product/<int:product_id>")
def product_detail(product_id):
    product = (
        Product.query
        .filter_by(
            id=product_id,
            is_active=True,
        )
        .first_or_404()
    )

    return render_template(
        "business/product.html",
        product=product,
    )


@business_bp.post("/cart/add/<int:product_id>")
def add_to_cart(product_id):
    product = (
        Product.query
        .filter_by(
            id=product_id,
            is_active=True,
        )
        .first_or_404()
    )

    if product.stock < 1:
        flash(
            "This product is currently out of stock.",
            "error",
        )

        return redirect(
            request.referrer
            or url_for("business.index")
        )

    try:
        quantity = max(
            1,
            int(request.form.get("quantity", "1")),
        )
    except (ValueError, TypeError):
        quantity = 1

    cart = _cart()

    current = int(
        cart.get(str(product.id), 0)
    )

    cart[str(product.id)] = min(
        current + quantity,
        product.stock,
    )

    _save_cart(cart)

    flash(
        f"{product.name} added to your cart.",
        "success",
    )

    return redirect(
        request.referrer
        or url_for("business.index")
    )


@business_bp.route("/cart", methods=["GET", "POST"])
def cart():
    if request.method == "POST":
        cart_data = {}

        for key, value in request.form.items():
            if not key.startswith("qty_"):
                continue

            product_id = key[4:]

            try:
                product_id_int = int(product_id)
                quantity = int(value)
            except (ValueError, TypeError):
                continue

            if quantity > 0:
                product = (
                    Product.query
                    .filter_by(
                        id=product_id_int,
                        is_active=True,
                    )
                    .first()
                )

                if product and product.stock > 0:
                    cart_data[product_id] = min(
                        quantity,
                        product.stock,
                    )

        _save_cart(cart_data)

        flash(
            "Cart updated.",
            "success",
        )

        return redirect(
            url_for("business.cart")
        )

    items, total = _cart_products()

    return render_template(
        "business/cart.html",
        items=items,
        total=total,
    )


@business_bp.post("/cart/remove/<int:product_id>")
def remove_from_cart(product_id):
    cart = _cart()

    cart.pop(
        str(product_id),
        None,
    )

    _save_cart(cart)

    flash(
        "Item removed from cart.",
        "success",
    )

    return redirect(
        url_for("business.cart")
    )


@business_bp.route("/checkout", methods=["GET", "POST"])
@login_required
def checkout():
    items, total = _cart_products()

    if not items:
        flash(
            "Your cart is empty.",
            "error",
        )

        return redirect(
            url_for("business.index")
        )

    if request.method == "POST":

        # Fetch fresh product records and recheck prices and stock.
        # No order or stock changes happen before all checks pass.
        verified_items = []
        verified_total = Decimal("0")

        for item in items:

            product = (
                Product.query
                .filter_by(id=item["product"].id)
                .with_for_update()
                .populate_existing()
                .first()
            )

            if (
                not product
                or not product.is_active
                or product.stock < item["quantity"]
            ):
                flash(
                    f"Stock changed for "
                    f"{item['product'].name}. "
                    "Please review your cart.",
                    "error",
                )

                return redirect(
                    url_for("business.cart")
                )

            price = _whole_shilling_price(
                product.price
            )

            if price is None:
                flash(
                    f"{product.name} has an invalid price. "
                    "Only positive whole-shilling prices are "
                    "accepted. Please contact the store administrator.",
                    "error",
                )

                return redirect(
                    url_for("business.cart")
                )

            quantity = item["quantity"]

            subtotal = price * quantity
            verified_total += subtotal

            verified_items.append(
                {
                    "product": product,
                    "quantity": quantity,
                    "price": price,
                }
            )

        # Validate the final order total as well.
        if _whole_shilling_price(verified_total) is None:
            flash(
                "The order total is invalid. "
                "Please review your cart or contact support.",
                "error",
            )

            return redirect(
                url_for("business.cart")
            )

        # All validation has passed. Create the order.
        order = Order(
            user_id=current_user.id,
            total=verified_total,
            payment_status="unpaid",
            order_status="pending",
        )

        db.session.add(order)
        db.session.flush()

        # Reduce stock and create order items using verified prices.
        for item in verified_items:
            product = item["product"]

            product.stock -= item["quantity"]

            db.session.add(
                OrderItem(
                    order_id=order.id,
                    product_id=product.id,
                    quantity=item["quantity"],
                    price=item["price"],
                )
            )

        db.session.add(
            Activity(
                user_id=current_user.id,
                action=f"Created order #{order.id}",
                path=request.path,
                ip_address=request.remote_addr,
                user_agent=request.headers.get(
                    "User-Agent",
                    "",
                )[:500],
            )
        )

        db.session.commit()

        _save_cart({})

        return redirect(
            url_for(
                "business.pay_order",
                order_id=order.id,
            )
        )

    return render_template(
        "business/checkout.html",
        items=items,
        total=total,
    )


@business_bp.route(
    "/pay/<int:order_id>",
    methods=["GET", "POST"],
)
@login_required
def pay_order(order_id):

    order = (
        Order.query
        .filter_by(
            id=order_id,
            user_id=current_user.id,
        )
        .first_or_404()
    )

    if order.payment_status == "paid":
        flash(
            "This order has already been paid.",
            "success",
        )

        return redirect(
            url_for(
                "business.order_confirmation",
                order_id=order.id,
            )
        )

    payment = (
        MpesaPayment.query
        .filter_by(order_id=order.id)
        .first()
    )

    # A pending or initiating request must not be submitted again.
    if payment and payment.status in (
        "pending",
        "initiating",
    ):
        return redirect(
            url_for(
                "business.payment_pending",
                order_id=order.id,
            )
        )

    if request.method == "POST":

        try:
            phone = normalize_phone(
                request.form.get("phone", "")
            )

            callback_url = current_app.config.get(
                "MPESA_CALLBACK_URL",
                "",
            ).strip()

            if not callback_url:
                flash(
                    "M-Pesa is temporarily unavailable. "
                    "Please contact support.",
                    "error",
                )

                return render_template(
                    "business/pay.html",
                    order=order,
                    payment=payment,
                )

            # Validate the order amount before requesting payment.
            amount = _whole_shilling_price(order.total)

            if amount is None:
                flash(
                    "This order has an invalid payment amount. "
                    "Please contact support.",
                    "error",
                )

                return render_template(
                    "business/pay.html",
                    order=order,
                    payment=payment,
                )

            # Save the payment attempt before contacting Safaricom.
            if payment is None:
                payment = MpesaPayment(
                    order_id=order.id,
                    phone_number=phone,
                    amount=amount,
                    status="initiating",
                )

                db.session.add(payment)

            else:
                payment.phone_number = phone
                payment.amount = amount
                payment.status = "initiating"

                payment.merchant_request_id = None
                payment.checkout_request_id = None
                payment.mpesa_receipt = None
                payment.result_code = None
                payment.result_description = None
                payment.transaction_date = None

            order.payment_status = "pending"

            db.session.commit()

            # Send the STK Push only after recording the attempt.
            data, normalized = initiate_stk_push(
                order.id,
                amount,
                phone,
                callback_url,
            )

            response_code = str(
                data.get("ResponseCode", "")
            )

            # Safaricom explicitly rejected the request.
            if response_code != "0":

                payment.status = "failed"

                payment.result_code = (
                    response_code[:20]
                    if response_code
                    else None
                )

                payment.result_description = str(
                    data.get(
                        "ResponseDescription",
                        "Safaricom rejected the payment request.",
                    )
                )[:255]

                order.payment_status = "failed"

                db.session.commit()

                flash(
                    "Safaricom could not start the payment. "
                    "Please try again.",
                    "error",
                )

                return redirect(
                    url_for(
                        "business.pay_order",
                        order_id=order.id,
                    )
                )

            checkout_request_id = data.get(
                "CheckoutRequestID"
            )

            if not checkout_request_id:

                # The request may have reached Safaricom.
                # Keep it pending to prevent duplicate payments.
                payment.status = "pending"

                payment.result_description = (
                    "The payment request was submitted, but "
                    "its reference could not be confirmed. "
                    "Please wait or contact support. "
                    "Do not submit another payment."
                )

                db.session.commit()

                return redirect(
                    url_for(
                        "business.payment_pending",
                        order_id=order.id,
                    )
                )

            payment.phone_number = normalized

            payment.checkout_request_id = (
                checkout_request_id
            )

            payment.merchant_request_id = (
                data.get("MerchantRequestID")
            )

            payment.status = "pending"

            payment.result_description = str(
                data.get(
                    "CustomerMessage",
                    data.get(
                        "ResponseDescription",
                        "Payment request sent to Safaricom.",
                    ),
                )
            )[:255]

            db.session.commit()

            return redirect(
                url_for(
                    "business.payment_pending",
                    order_id=order.id,
                )
            )

        except ValueError as exc:
            db.session.rollback()

            flash(
                str(exc),
                "error",
            )

            return render_template(
                "business/pay.html",
                order=order,
                payment=payment,
            )

        except Exception:

            current_app.logger.exception(
                "M-Pesa initiation could not be confirmed "
                "for order %s",
                order.id,
            )

            db.session.rollback()

            # A network error does not prove Safaricom rejected
            # the request. Keep it pending to avoid a duplicate charge.
            payment = (
                MpesaPayment.query
                .filter_by(order_id=order.id)
                .first()
            )

            if payment:
                payment.status = "pending"

                payment.result_description = (
                    "We could not confirm the payment request "
                    "outcome. Please wait or contact support "
                    "before trying again."
                )

                order.payment_status = "pending"

                try:
                    db.session.commit()

                except Exception:
                    db.session.rollback()

                    current_app.logger.exception(
                        "Could not save uncertain payment "
                        "status for order %s",
                        order.id,
                    )

            return redirect(
                url_for(
                    "business.payment_pending",
                    order_id=order.id,
                )
            )

    return render_template(
        "business/pay.html",
        order=order,
        payment=payment,
    )


@business_bp.route(
    "/payment-pending/<int:order_id>"
)
@login_required
def payment_pending(order_id):

    order = (
        Order.query
        .filter_by(
            id=order_id,
            user_id=current_user.id,
        )
        .first_or_404()
    )

    payment = (
        MpesaPayment.query
        .filter_by(order_id=order.id)
        .first()
    )

    if order.payment_status == "paid":
        return redirect(
            url_for(
                "business.order_confirmation",
                order_id=order.id,
            )
        )

    return render_template(
        "business/payment_pending.html",
        order=order,
        payment=payment,
    )


@business_bp.route(
    "/payment-status/<int:order_id>",
    methods=["GET"],
)
@login_required
def payment_status(order_id):

    order = Order.query.get_or_404(order_id)

    if order.user_id != current_user.id:
        abort(403)

    payment = (
        MpesaPayment.query
        .filter_by(order_id=order.id)
        .first()
    )

    if payment is None:
        safe_message = "Payment status is currently unavailable."

        return jsonify(
            {
                "order_id": order.id,
                "payment_status": order.payment_status or "unpaid",
                "payment_status_detail": None,
                "result_code": None,
                "result_description": safe_message,
                "paid": False,
                "cancelled": False,
                "failed": False,
                "pending": False,
                "status": None,
                "message": safe_message,
            }
        )

    status = (payment.status or "").lower()

    paid = (
        order.payment_status == "paid"
        or status == "paid"
    )

    cancelled = status == "cancelled"
    failed = status == "failed"

    pending = (
        status in ("pending", "initiating")
        and order.payment_status != "paid"
    )

    # Return customer-safe messages, never raw provider descriptions.
    if paid:
        safe_message = "Your payment has been received successfully."

    elif cancelled:
        safe_message = (
            "You cancelled the payment request. "
            "You can try again when ready."
        )

    elif failed:
        safe_message = (
            "Your payment was not completed. "
            "Please try again or contact support."
        )

    elif str(payment.result_code) == "0":
        safe_message = (
            "Your payment was received but requires "
            "additional verification. Please contact support."
        )

    elif pending:
        safe_message = (
            "Your payment request is being processed. "
            "Please wait."
        )

    else:
        safe_message = (
            "Payment status is currently unavailable. "
            "Please contact support if you need assistance."
        )

    return jsonify(
        {
            "order_id": order.id,
            "payment_status": order.payment_status or "unpaid",
            "payment_status_detail": status,

            # Do not expose internal Safaricom result codes.
            "result_code": None,
            "result_description": safe_message,

            "paid": paid,
            "cancelled": cancelled,
            "failed": failed,
            "pending": pending,
            "status": status,
            "message": safe_message,
        }
    )


@business_bp.post("/payment/callback")
@csrf.exempt
def mpesa_callback():

    payload = request.get_json(silent=True) or {}

    callback = (
        payload
        .get("Body", {})
        .get("stkCallback", {})
    )

    checkout_request_id = callback.get(
        "CheckoutRequestID"
    )

    result_code = callback.get("ResultCode")

    result_description = str(
        callback.get("ResultDesc", "")
    )[:255]

    if not checkout_request_id:
        current_app.logger.warning(
            "M-Pesa callback received without checkout ID."
        )

        return jsonify(
            {
                "ResultCode": 0,
                "ResultDesc": "Accepted",
            }
        )

    payment = (
        MpesaPayment.query
        .filter_by(
            checkout_request_id=checkout_request_id
        )
        .first()
    )

    if not payment:
        current_app.logger.warning(
            "M-Pesa callback received for an unknown checkout ID."
        )

        return jsonify(
            {
                "ResultCode": 0,
                "ResultDesc": "Accepted",
            }
        )

    # A confirmed successful payment must never be overwritten
    # by a later duplicate or conflicting callback.
    if payment.status == "paid":
        current_app.logger.info(
            "Duplicate callback ignored for paid order %s.",
            payment.order_id,
        )

        return jsonify(
            {
                "ResultCode": 0,
                "ResultDesc": "Accepted",
            }
        )

    result_code_string = (
        str(result_code)
        if result_code is not None
        else ""
    )

    payment.result_code = (
        result_code_string[:20]
        if result_code_string
        else None
    )

    payment.result_description = result_description

    # SUCCESS CALLBACK
    if result_code_string == "0":

        metadata = (
            callback
            .get("CallbackMetadata", {})
            .get("Item", [])
        )

        values = {
            item.get("Name"): item.get("Value")
            for item in metadata
            if item.get("Name")
        }

        receipt = values.get(
            "MpesaReceiptNumber"
        )

        callback_amount = values.get("Amount")

        # A successful callback must include a receipt and amount.
        if not receipt or callback_amount is None:

            payment.result_description = (
                "Safaricom reported success, but the receipt "
                "or payment amount could not be verified. "
                "Manual verification is required."
            )

            current_app.logger.error(
                "M-Pesa success callback missing verification "
                "details for order %s.",
                payment.order_id,
            )

            db.session.commit()

            return jsonify(
                {
                    "ResultCode": 0,
                    "ResultDesc": "Accepted",
                }
            )

        try:
            received_amount = Decimal(
                str(callback_amount)
            )

            expected_amount = Decimal(
                str(payment.order.total)
            )

            recorded_amount = Decimal(
                str(payment.amount)
            )

        except (InvalidOperation, TypeError, ValueError):

            current_app.logger.error(
                "Invalid M-Pesa amount metadata for order %s.",
                payment.order_id,
            )

            payment.result_description = (
                "Payment amount could not be verified. "
                "Manual verification is required."
            )

            db.session.commit()

            return jsonify(
                {
                    "ResultCode": 0,
                    "ResultDesc": "Accepted",
                }
            )

        if (
            received_amount != expected_amount
            or received_amount != recorded_amount
        ):

            current_app.logger.error(
                "M-Pesa amount mismatch for order %s.",
                payment.order_id,
            )

            payment.result_description = (
                "Payment amount does not match the order total. "
                "Manual verification is required."
            )

            db.session.commit()

            return jsonify(
                {
                    "ResultCode": 0,
                    "ResultDesc": "Accepted",
                }
            )

        # Only mark the order paid after verification.
        payment.status = "paid"

        payment.mpesa_receipt = str(receipt)[:100]

        transaction_date = values.get(
            "TransactionDate"
        )

        payment.transaction_date = (
            str(transaction_date)[:30]
            if transaction_date is not None
            else None
        )

        payment.amount = received_amount

        payment.order.payment_status = "paid"
        payment.order.order_status = "processing"

        current_app.logger.info(
            "M-Pesa payment verified successfully for order %s.",
            payment.order_id,
        )

    # CUSTOMER CANCELLED
    elif result_code_string == "1032":

        payment.status = "cancelled"

        payment.order.payment_status = "failed"

        current_app.logger.info(
            "Customer cancelled M-Pesa payment for order %s.",
            payment.order_id,
        )

    # OTHER FAILED TRANSACTIONS
    else:

        payment.status = "failed"

        payment.order.payment_status = "failed"

        current_app.logger.warning(
            "M-Pesa payment failed for order %s. Result code: %s",
            payment.order_id,
            result_code_string,
        )

    db.session.commit()

    return jsonify(
        {
            "ResultCode": 0,
            "ResultDesc": "Accepted",
        }
    )


@business_bp.route("/orders")
@login_required
def orders():

    orders = (
        Order.query
        .filter_by(
            user_id=current_user.id
        )
        .order_by(
            Order.created_at.desc()
        )
        .all()
    )

    return render_template(
        "business/my_orders.html",
        orders=orders,
    )


@business_bp.route(
    "/orders/<int:order_id>"
)
@login_required
def order_confirmation(order_id):

    order = (
        Order.query
        .filter_by(
            id=order_id,
            user_id=current_user.id,
        )
        .first_or_404()
    )

    return render_template(
        "business/order_confirmation.html",
        order=order,
    )
