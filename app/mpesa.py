import base64
from datetime import datetime
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation

import requests
from flask import current_app


SANDBOX_BASE = "https://sandbox.safaricom.co.ke"
PRODUCTION_BASE = "https://api.safaricom.co.ke"


def _base_url():
    return (
        PRODUCTION_BASE
        if current_app.config.get("MPESA_ENV", "sandbox") == "production"
        else SANDBOX_BASE
    )


def get_access_token():
    consumer_key = current_app.config.get("MPESA_CONSUMER_KEY", "")
    consumer_secret = current_app.config.get("MPESA_CONSUMER_SECRET", "")

    if not consumer_key or not consumer_secret:
        raise RuntimeError(
            "MPESA_CONSUMER_KEY and MPESA_CONSUMER_SECRET are required."
        )

    response = requests.get(
        f"{_base_url()}/oauth/v1/generate?grant_type=client_credentials",
        auth=(consumer_key, consumer_secret),
        timeout=30,
    )

    response.raise_for_status()

    data = response.json()
    token = data.get("access_token")

    if not token:
        raise RuntimeError("Daraja did not return an access token.")

    return token


def _timestamp():
    return datetime.now(
        ZoneInfo("Africa/Nairobi")
    ).strftime("%Y%m%d%H%M%S")


def stk_password(timestamp):
    shortcode = current_app.config.get("MPESA_SHORTCODE", "")
    passkey = current_app.config.get("MPESA_PASSKEY", "")

    if not shortcode or not passkey:
        raise RuntimeError(
            "MPESA_SHORTCODE and MPESA_PASSKEY are required."
        )

    raw = f"{shortcode}{passkey}{timestamp}".encode()

    return base64.b64encode(raw).decode()


def normalize_phone(phone):
    """
    Convert common Kenyan phone-number formats
    into the 12-digit format required by M-Pesa.

    Accepted examples:
        0712345678
        0712 345 678
        +254712345678
        254712345678
        712345678
    """

    digits = "".join(ch for ch in str(phone or "") if ch.isdigit())

    if digits.startswith("0") and len(digits) == 10:
        return "254" + digits[1:]

    if digits.startswith("7") and len(digits) == 9:
        return "254" + digits

    if digits.startswith("254") and len(digits) == 12:
        return digits

    raise ValueError(
        "Enter a valid Kenyan M-Pesa number, e.g. 0712345678."
    )


def validate_mpesa_amount(amount):
    """
    Accept only positive, finite, whole-shilling amounts.
    Return the validated amount as an integer.
    """

    try:
        value = Decimal(str(amount))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(
            "Invalid payment amount. Enter a whole-shilling amount."
        )

    if (
        not value.is_finite()
        or value <= 0
        or value != value.to_integral_value()
    ):
        raise ValueError(
            "M-Pesa payments must be positive whole-shilling amounts. "
            "Decimal amounts are not accepted."
        )

    return int(value)


def initiate_stk_push(order_id, amount, phone, callback_url):

    # Validate before making any network requests.
    validated_amount = validate_mpesa_amount(amount)

    normalized_phone = normalize_phone(phone)

    token = get_access_token()
    timestamp = _timestamp()

    shortcode = current_app.config.get(
        "MPESA_SHORTCODE", ""
    )

    till_number = current_app.config.get(
        "MPESA_TILL_NUMBER", ""
    )

    transaction_type = current_app.config.get(
        "MPESA_TRANSACTION_TYPE",
        "CustomerBuyGoodsOnline"
    )

    if not shortcode or not till_number:
        raise RuntimeError(
            "M-Pesa Business Shortcode and Till Number are required."
        )

    if transaction_type != "CustomerBuyGoodsOnline":
        raise RuntimeError(
            "Incorrect transaction type for Buy Goods."
        )

    payload = {
        "BusinessShortCode": shortcode,
        "Password": stk_password(timestamp),
        "Timestamp": timestamp,
        "TransactionType": transaction_type,
        "Amount": validated_amount,
        "PartyA": normalized_phone,
        "PartyB": till_number,
        "PhoneNumber": normalized_phone,
        "CallBackURL": callback_url,
        "AccountReference": f"ORDER{order_id}",
        "TransactionDesc": f"Payment for order {order_id}",
    }

    response = requests.post(
        f"{_base_url()}/mpesa/stkpush/v1/processrequest",
        json=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        timeout=30,
    )

    if not response.ok:
        raise RuntimeError(
            f"M-Pesa API returned HTTP {response.status_code}: "
            f"{response.text}"
        )

    return response.json(), normalized_phone
