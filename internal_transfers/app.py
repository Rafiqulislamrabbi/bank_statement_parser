import os
import json
from datetime import datetime

from flask import Flask, request, jsonify
from google import genai
from google.genai import types


app = Flask(__name__)


# ----------------------------------
# Configuration
# ----------------------------------

GCP_PROJECT = os.getenv("GCP_PROJECT", "jobkhuzi")
GCP_LOCATION = os.getenv("GCP_LOCATION", "global")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

gemini_client = None


# ----------------------------------
# Gemini Client
# ----------------------------------

def get_gemini_client():
    global gemini_client

    if gemini_client is None:
        gemini_client = genai.Client(
            vertexai=True,
            project=GCP_PROJECT,
            location=GCP_LOCATION
        )

    return gemini_client


# ----------------------------------
# Helper Functions
# ----------------------------------

def get_amount(value):
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        raise ValueError(f"Invalid amount: {value}")


def load_request_data():
    """Read uploaded JSON files (multipart/form-data, any field name).

    Falls back to a raw JSON body when no file is uploaded.
    """

    uploads = [f for files in request.files.listvalues() for f in files if f.filename]

    if not uploads:
        data = request.get_json(silent=True)

        if data is None:
            raise ValueError("Please upload one or more JSON files.")

        return data

    documents = []

    for upload in uploads:
        try:
            documents.append(json.load(upload.stream))
        except (ValueError, UnicodeDecodeError):
            raise ValueError(f"File '{upload.filename}' is not valid JSON.")

    return documents


def get_account_number(account):
    return str(account.get("account_number") or account.get("acc_no") or "")


def normalize_account(item):
    """Flatten a one-account file: bank_details / account_holder at top level."""

    account = dict(item)
    details = item.get("bank_details")
    holder = item.get("account_holder")

    if isinstance(details, dict):
        for key in ("bank_name", "account_number", "account_type"):
            if details.get(key) and not account.get(key):
                account[key] = details[key]

    if isinstance(holder, dict) and not account.get("account_name"):
        account["account_name"] = holder.get("name") or holder.get("full_name") or ""

    if "closing_balance" in item and not isinstance(item.get("summary"), dict):
        account["summary"] = {"closing_balance": item["closing_balance"]}

    return account


def extract_accounts(item):
    """Return bank accounts from one statement file, an account, or a list of them."""

    if isinstance(item, list):
        return [a for element in item for a in extract_accounts(element)]

    if not isinstance(item, dict):
        return []

    # A single bank account (or a one-account statement file).
    if isinstance(item.get("transactions"), list):
        return [normalize_account(item)]

    # A statement file containing bank accounts.
    for key in ("bank_accounts", "accounts"):
        if isinstance(item.get(key), list):
            return extract_accounts(item[key])

    # A wrapper such as {"file1": {...}, "file2": {...}}.
    return [a for value in item.values() for a in extract_accounts(value)]


def get_bank_accounts(data):
    """Get all bank accounts from one or many statement JSON files.

    The same account appearing in more than one file is merged into one.
    """

    merged = {}

    for account in extract_accounts(data):
        number = get_account_number(account)

        if number not in merged:
            merged[number] = dict(account, transactions=list(account["transactions"]))
        else:
            merged[number]["transactions"].extend(account["transactions"])
            # A per-file summary no longer describes the merged account.
            merged[number].pop("summary", None)

    return list(merged.values())


def get_customer_name(data, accounts):
    """Find the customer name from any statement file, else from accounts."""

    documents = data if isinstance(data, list) else (
        list(data.values()) if isinstance(data, dict) and "account_holder" not in data
        and "bank_accounts" not in data else [data]
    )

    for document in documents:
        if isinstance(document, dict):
            holder = document.get("account_holder")
            if isinstance(holder, dict):
                name = holder.get("full_name") or holder.get("name")
                if name:
                    return name

    return next(
        (a.get("account_name") for a in accounts if a.get("account_name")),
        ""
    )


def get_transaction_type(transaction):
    """Find whether a transaction is DEBIT or CREDIT."""

    type_key = next(
        (k for k in ("transaction_type", "type") if k in transaction), None
    )

    if type_key:
        transaction_type = str(transaction[type_key]).upper()

        amount = get_amount(transaction.get("amount"))

        return transaction_type, amount

    debit = get_amount(transaction.get("debit"))
    credit = get_amount(transaction.get("credit"))

    if debit > 0:
        return "DEBIT", debit

    if credit > 0:
        return "CREDIT", credit

    return None, 0


def get_all_transactions(accounts):
    """Collect transactions from all bank accounts."""

    all_transactions = []

    for account in accounts:

        account_number = str(
            account.get("account_number")
            or account.get("acc_no")
            or ""
        )

        for transaction in account["transactions"]:

            transaction_type, amount = get_transaction_type(transaction)

            if transaction_type not in ["DEBIT", "CREDIT"]:
                continue

            if amount <= 0:
                continue

            transaction_data = {
                "id": f"T{len(all_transactions) + 1}",
                "account_number": account_number,
                "bank_name": account.get("bank_name", ""),
                "date": transaction.get("date", ""),
                "description": transaction.get("description", ""),
                "type": transaction_type,
                "amount": amount,
            }

            # Keep additional transfer information.
            for field in [
                "transfer_reference",
                "source_account",
                "destination_account",
                "category"
            ]:
                if transaction.get(field):
                    transaction_data[field] = transaction[field]

            all_transactions.append(transaction_data)

    return all_transactions


# ----------------------------------
# Account Summary
# ----------------------------------

def get_account_summary(account):

    transactions = account["transactions"]
    summary = account.get("summary") or {}

    total_credit = summary.get(
        "total_credits",
        summary.get("total_credit")
    )

    total_debit = summary.get(
        "total_debits",
        summary.get("total_debit")
    )

    if total_credit is None:
        total_credit = 0

        for transaction in transactions:
            total_credit += get_amount(transaction.get("credit"))

            if str(transaction.get("transaction_type") or transaction.get("type") or "").upper() == "CREDIT":
                total_credit += get_amount(transaction.get("amount"))

    if total_debit is None:
        total_debit = 0

        for transaction in transactions:
            total_debit += get_amount(transaction.get("debit"))

            if str(transaction.get("transaction_type") or transaction.get("type") or "").upper() == "DEBIT":
                total_debit += get_amount(transaction.get("amount"))

    closing_balance = summary.get("closing_balance")

    if closing_balance is None:
        for transaction in reversed(transactions):
            balance = transaction.get("balance_after_transaction", transaction.get("balance"))
            if balance is not None:
                closing_balance = balance
                break

    return {
        "total_credit": total_credit,
        "total_debit": total_debit,
        "closing_balance": closing_balance
    }


# ----------------------------------
# Gemini Internal Transfer Detection
# ----------------------------------

def find_internal_transfers(transactions):

    prompt = """
    You are a financial analyst.

    These transactions belong to ONE person who has multiple bank accounts.

    Your job is to find INTERNAL TRANSFERS.

    An internal transfer means:
    Money was sent from one account and received in another
    account belonging to the same person.

    Rules:

    1. One transaction must be DEBIT.
    2. Another transaction must be CREDIT.
    3. Both must belong to different bank accounts.
    4. Amounts must match.
    5. Transaction dates should be within 3 days.
    6. Check transfer_reference, account numbers and descriptions.
    7. Do not match salary, shopping, rent or unrelated payments.
    8. Each transaction can be used only once.

    Return ONLY JSON in this format:

    {
        "transfers": [
            {
                "debit_id": "T1",
                "credit_id": "T5",
                "confidence": 0.98,
                "reason": "Matching amount and transfer reference"
            }
        ]
    }

    If no transfers are found:

    {
        "transfers": []
    }

    TRANSACTIONS:
    """

    response = get_gemini_client().models.generate_content(
        model=GEMINI_MODEL,
        contents=prompt + json.dumps(
            transactions,
            ensure_ascii=False
        ),
        config=types.GenerateContentConfig(
            temperature=0.1,
            response_mime_type="application/json"
        )
    )

    return json.loads(response.text).get("transfers", [])


# ----------------------------------
# Validate Gemini Results
# ----------------------------------

def validate_transfers(suggested_transfers, transactions):

    transaction_map = {
        transaction["id"]: transaction
        for transaction in transactions
    }

    used_transactions = set()
    valid_transfers = []

    for transfer in suggested_transfers:

        debit = transaction_map.get(transfer.get("debit_id"))
        credit = transaction_map.get(transfer.get("credit_id"))

        if not debit or not credit:
            continue

        if debit["id"] in used_transactions:
            continue

        if credit["id"] in used_transactions:
            continue

        if debit["type"] != "DEBIT":
            continue

        if credit["type"] != "CREDIT":
            continue

        if debit["account_number"] == credit["account_number"]:
            continue

        if abs(debit["amount"] - credit["amount"]) > 0.01:
            continue

        used_transactions.add(debit["id"])
        used_transactions.add(credit["id"])

        valid_transfers.append({
            "debit": debit,
            "credit": credit
        })

    return valid_transfers


# ----------------------------------
# Prepare Internal Transfer Records
# ----------------------------------

def create_transfer_records(transfers):

    account_transactions = {}

    for index, transfer in enumerate(transfers, start=1):

        debit = transfer["debit"]
        credit = transfer["credit"]

        transfer_id = f"TXN{index:03d}"

        # Debit account record
        debit_record = {
            "transaction_id": transfer_id,
            "date": debit["date"],
            "type": "OWN_ACCOUNT_TRANSFER",
            "direction": "DEBIT",
            "amount": debit["amount"],
            "description": debit["description"],
            "counterparty_bank": credit["bank_name"],
            "counterparty_account": credit["account_number"]
        }

        # Credit account record
        credit_record = {
            "transaction_id": transfer_id,
            "date": credit["date"],
            "type": "OWN_ACCOUNT_TRANSFER",
            "direction": "CREDIT",
            "amount": credit["amount"],
            "description": credit["description"],
            "counterparty_bank": debit["bank_name"],
            "counterparty_account": debit["account_number"]
        }

        account_transactions.setdefault(
            debit["account_number"], []
        ).append(debit_record)

        account_transactions.setdefault(
            credit["account_number"], []
        ).append(credit_record)

    return account_transactions


# ----------------------------------
# Prepare Final Bank Statements
# ----------------------------------

def create_bank_statements(accounts, account_transactions, customer_name):

    statements = []

    for account in accounts:

        account_number = str(
            account.get("account_number")
            or account.get("acc_no")
            or ""
        )

        transactions = account_transactions.get(account_number, [])

        summary = get_account_summary(account)

        summary["total_credit_internal"] = sum(
            transaction["amount"]
            for transaction in transactions
            if transaction["direction"] == "CREDIT"
        )

        summary["total_debit_internal"] = sum(
            transaction["amount"]
            for transaction in transactions
            if transaction["direction"] == "DEBIT"
        )

        statements.append({
            "bank_name": account.get("bank_name", ""),
            "account_number": account_number,
            "account_name": account.get("account_name") or customer_name,
            "account_type": account.get("account_type"),
            "summary": summary,
            "transactions": sorted(
                transactions,
                key=lambda transaction: transaction["date"]
            )
        })

    return statements


# ----------------------------------
# API Endpoint
# ----------------------------------

@app.route("/analyze", methods=["POST"])
def analyze_bank_statements():

    try:
        data = load_request_data()
    except ValueError as error:
        return jsonify(error=str(error)), 400

    try:

        # Step 1: Get bank accounts
        accounts = get_bank_accounts(data)

        # Step 2: Collect all transactions
        transactions = get_all_transactions(accounts)

        # Step 3: Ask Gemini to find internal transfers
        # Nothing to match with fewer than two accounts.
        suggested_transfers = (
            find_internal_transfers(transactions)
            if len({t["account_number"] for t in transactions}) > 1
            else []
        )

        # Step 4: Validate Gemini results
        valid_transfers = validate_transfers(
            suggested_transfers,
            transactions
        )

        # Step 5: Create transfer records
        account_transactions = create_transfer_records(
            valid_transfers
        )

        # Step 6: Get customer name
        customer_name = get_customer_name(data, accounts)

        # Step 7: Create final statements
        bank_statements = create_bank_statements(
            accounts,
            account_transactions,
            customer_name
        )

        return jsonify({
            "customer_name": customer_name,
            "bank_statements": bank_statements
        })

    except ValueError as error:
        return jsonify(error=str(error)), 400

    except Exception as error:
        return jsonify(error=f"Analysis failed: {error}"), 502


# ----------------------------------
# Run Application
# ----------------------------------

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=True
    )
