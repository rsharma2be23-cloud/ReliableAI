"""AI-authored simulated shop prompts, never presented as customer traffic.

Each supported tuple gives development, calibration and two final examples.
"""

SUPPORTED = {
    "cancel_order": (
        "Void the lamp purchase before it leaves",
        "Stop my paid order from going out",
        "Call off the purchase of those headphones",
        "I got billed for both orders, please cancel the second one",
    ),
    "change_order": (
        "Swap the ring size on my order",
        "Adjust the order quantity after checkout",
        "My purchase should include a second book",
        "Replace the red shirt with blue on this order",
    ),
    "change_shipping_address": (
        "Reroute the prepaid box to my flat",
        "Correct the ship-to line on the order",
        "I entered the bank's address for delivery by mistake, fix it",
        "The parcel needs to go to my office instead",
    ),
    "check_cancellation_fee": (
        "What charge applies for cancelling a paid order",
        "Will you bill a penalty to void this purchase",
        "Is there a fee for backing out of an order",
        "If I cancel the sofa today how much will you deduct",
    ),
    "check_invoice": (
        "Can you verify my billed amount on the invoice",
        "Show me what's on my last invoice",
        "Does my invoice reflect the store credit",
        "Explain the tax line on this purchase invoice",
    ),
    "check_payment_methods": (
        "Does your checkout take bank transfers",
        "Can the courier take cash for the order",
        "Which debit cards work at checkout",
        "Can I pay your shop by wire",
    ),
    "check_refund_policy": (
        "Does the store refund clearance goods",
        "How soon must I ask for my money back under your terms",
        "Are opened items eligible for reimbursement",
        "What's the time limit on your refund guarantee",
    ),
    "complaint": (
        "File a grievance about rude staff",
        "I want to lodge a complaint against the courier",
        "Report awful treatment at your shop",
        "Please open a formal complaint about this damaged box",
    ),
    "contact_customer_service": (
        "What's the support mailbox for billing",
        "How can I reach the service desk about a refund",
        "Give me the store helpline number",
        "I need contact details for your support team",
    ),
    "contact_human_agent": (
        "Pass me to a person who handles refunds",
        "Can a live operator join this chat",
        "No bots, get a real support rep",
        "Connect me to an employee about checkout",
    ),
    "create_account": (
        "Start a buyer profile for me",
        "I want to sign up as a customer",
        "How can I open an account on your store",
        "Enroll me as a new shopper",
    ),
    "delete_account": (
        "Erase my store membership and account",
        "I want my shopper profile permanently removed",
        "Cancel my shop account for good",
        "Close the account tied to my purchases",
    ),
    "delivery_options": (
        "Can I choose express shipping",
        "Do you offer parcel lockers for pickup",
        "What shipping services can I pick at checkout",
        "Is delivery to a collection point available",
    ),
    "delivery_period": (
        "What's your standard shipping turnaround",
        "If I buy now how many days till it comes",
        "How long does express delivery usually take",
        "How fast can this shop deliver to a flat",
    ),
    "edit_account": (
        "Update the surname on my shopper account",
        "Change my profile's contact number",
        "I need to correct my account email",
        "My customer profile has the wrong birthday, please edit it",
    ),
    "get_invoice": (
        "Send the bill for my recent purchase",
        "Download an invoice for the order I paid for",
        "Email my tax invoice for these shoes",
        "Can I have a duplicate of the sales invoice",
    ),
    "get_refund": (
        "Return the price of my broken chair",
        "Please credit my card for the returned jacket",
        "I want a refund on my faulty kettle",
        "Send my money back for the shoes I mailed you",
    ),
    "newsletter_subscription": (
        "Sign me up for the weekly store emails",
        "Take me off the newsletter list",
        "Stop sending your sales bulletin",
        "Can I subscribe to shop news",
    ),
    "payment_issue": (
        "Your checkout keeps refusing my debit card",
        "I paid but your basket says payment failed",
        "You charged me twice at checkout for one jacket",
        "Your shop won't process my card payment",
    ),
    "place_order": (
        "Buy the charger with my saved card",
        "Put through my order for kitchen towels",
        "I'd like to purchase the table online",
        "Submit my basket as a new order",
    ),
    "recover_password": (
        "Forgot my store password, send a reset",
        "Help me recover my login password",
        "I'm locked out because I lost my password",
        "Where can I request a new password for shopping",
    ),
    "registration_problems": (
        "The join form won't accept my email",
        "Shop registration fails on the last page",
        "Trying to sign up but the page crashes",
        "Account creation keeps giving an error",
    ),
    "review": (
        "Where can I leave a product rating",
        "I want to post feedback for these shoes",
        "Let me write my review of the new cooker",
        "Help me rate my purchase with stars",
    ),
    "set_up_shipping_address": (
        "Save my first delivery location",
        "Where do I enter a shipping address for future buys",
        "Add another destination to my address book for shipping",
        "Set a default delivery address for my shop profile",
    ),
    "switch_account": (
        "Use a different shopper login",
        "Move to my other account on this store",
        "How can I toggle between my two profiles",
        "I need to switch from the work account to my own",
    ),
    "track_order": (
        "My shipment is late, locate it",
        "Where is the order paid by bank transfer",
        "Find my parcel after dispatch",
        "Has my prepaid order reached the depot",
    ),
    "track_refund": (
        "Has the seller credited my returned item yet",
        "I am waiting on the refund for my coat",
        "Where is the card refund you issued for my return",
        "Your refund hasn't reached my bank, trace it",
    ),
}

# Transactions and reimbursements outside the retail service, plus underspecified requests.
NEAR = (
    (
        "Refund the interest on my loan",
        "Undo a bank wire",
        "Am I owed a tax rebate",
        "Reverse this debit for overdraft protection",
        "Cancel the insurance renewal",
        "How do I claim my rail fare back",
    ),
    (
        "Could the bank reimburse my transfer charge",
        "Stop the standing instruction on my savings account",
        "I need a refund of my parking ticket",
        "Is the airline cancellation penalty waived",
        "When will my tax refund arrive",
        "Return the premium on my travel policy",
    ),
    (
        "Has my income tax overpayment been repaid",
        "My gym charged a membership fee after I quit, refund it",
        "Cancel the cheque I wrote yesterday",
        "Trace the cashback on my credit card rewards",
        "Can I get my tuition deposit refunded",
        "Does the hotel refund a booking fee",
    ),
    (
        "Where is my tax refund check",
        "I need a refund for a train ticket",
        "How much does my bank charge to cancel a wire",
        "Will the airline return my baggage fee",
        "Stop the direct debit for rent",
        "Trace the pension payment to my bank account",
    ),
)
AMBIGUOUS = (
    (
        "Is it free",
        "Reverse that",
        "Still nothing",
        "Something with a charge",
        "Do I have one",
        "Help with the last thing",
    ),
    (
        "I changed my mind",
        "Get rid of this",
        "It's missing",
        "Which one was paid",
        "That's the wrong one",
        "Any news yet",
    ),
    (
        "Need that back",
        "What about the money",
        "It didn't happen",
        "Now change mine",
        "Can you sort it out",
        "How much for that",
    ),
    (
        "Why was it stopped",
        "Do the other one",
        "Just undo it please",
        "What's going on here",
        "Which details",
        "I'm still waiting",
    ),
)
