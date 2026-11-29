# app.py
"""GET /subscriptions

Lists all subscriptions for the authenticated user, newest first. Protected
by the Cognito Lambda Authorizer — `email` comes from the verified token
(requestContext.authorizer.email), no query parameter needed anymore.
Deleted subscriptions (soft-deleted, see SubscriptionStatus.DELETED) are
left out.
"""
import traceback

from boto3.dynamodb.conditions import Attr, Key

from http_utils import get_authenticated_email, json_response
from subscription import SubscriptionStatus, get_subscriptions_table


def lambda_handler(event, context):
    # Catch-all so an unexpected crash still returns CORS headers instead of
    # a raw Lambda error the browser reports as an opaque "Failed to fetch".
    try:
        return _handle(event)
    except Exception:
        traceback.print_exc()
        return json_response(500, {"message": "Internal server error"})


def _handle(event):
    email = get_authenticated_email(event)

    table = get_subscriptions_table()
    # Deleted items stay in the partition for good, so follow LastEvaluatedKey
    # rather than trusting one page to hold everything.
    items = []
    kwargs = {
        "KeyConditionExpression": Key("email").eq(email),
        "FilterExpression": Attr("status").ne(SubscriptionStatus.DELETED.value),
    }
    while True:
        result = table.query(**kwargs)
        items.extend(result.get("Items", []))
        if "LastEvaluatedKey" not in result:
            break
        kwargs["ExclusiveStartKey"] = result["LastEvaluatedKey"]

    # Unlike Transaction's sk, subscriptionId isn't date-prefixed, so newest-first
    # sorting is done here rather than via ScanIndexForward on the base table.
    items.sort(key=lambda item: item["createdAt"], reverse=True)

    return json_response(200, {"subscriptions": items})


if __name__ == "__main__":
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass

    TEST_EMAIL = "jane@test"

    event = {"requestContext": {"authorizer": {"email": TEST_EMAIL}}}
    result = lambda_handler(event, None)
    print(result)
