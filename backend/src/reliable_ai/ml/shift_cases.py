"""Manual stress test v2, two unseen-style messages per class. Evaluation only."""

SHIFT_V2 = {
    "cancel_order": (
        "Kill order 458 before tonight",
        "Please reverse yesterday's accidental buy",
    ),
    "change_order": (
        "Wrong size in my order, can you swap it?",
        "Add one more item to what I just bought",
    ),
    "change_shipping_address": (
        "I used my previous home for delivery by mistake",
        "Can this go to a different street instead",
    ),
    "check_cancellation_fee": (
        "Cost to back out of the sale?",
        "Do cancellations carry a penalty",
    ),
    "check_invoice": (
        "Why is the tax on this invoice so high",
        "Where do I inspect an old bill",
    ),
    "check_payment_methods": ("Do you take Discover", "Can I use cash at the door"),
    "check_refund_policy": (
        "How long is your returns window",
        "What are the conditions for getting reimbursed",
    ),
    "complaint": (
        "Your courier broke the garden gate. I want to complain",
        "Lodge a formal grievance for poor service",
    ),
    "contact_customer_service": (
        "Support line number?",
        "Where can I email the help desk",
    ),
    "contact_human_agent": (
        "Transfer this chat to staff",
        "Is there an operator who could jump in",
    ),
    "create_account": (
        "First time here, how do I join",
        "I'd like to open a store profile",
    ),
    "delete_account": (
        "Erase my profile permanently please",
        "Close my membership for good",
    ),
    "delivery_options": (
        "Is locker pickup supported",
        "Which couriers can I choose from",
    ),
    "delivery_period": (
        "How many days does standard shipping take",
        "Would express arrive by Friday",
    ),
    "edit_account": (
        "My last name needs updating on my profile",
        "How do I amend the mobile number on file",
    ),
    "get_invoice": ("Email a VAT receipt to me", "Need a PDF copy of my bill"),
    "get_refund": (
        "The kettle leaks. Please credit the purchase back",
        "I'd like a reffund for this faulty device",
    ),
    "newsletter_subscription": (
        "Stop promotional emails from your store",
        "Sign me up for the weekly deals",
    ),
    "payment_issue": (
        "The debit went through but the sale failed",
        "Payment declined despite enough funds",
    ),
    "place_order": (
        "Walk me through buying these headphones",
        "How do I submit what's in my basket",
    ),
    "recover_password": (
        "Can't recall my login password anymore",
        "Send a pasword recovery code",
    ),
    "registration_problems": (
        "The join button won't work",
        "Signing up keeps giving me an error",
    ),
    "review": ("Can I leave stars for my purchase", "Where do I post product feedback"),
    "set_up_shipping_address": (
        "Save my flat as the default destination",
        "Add a delivery location to my address book",
    ),
    "switch_account": (
        "Use my work profile for this session",
        "How can I log in as a different user",
    ),
    "track_order": (
        "Any movement on my delivery",
        "Tracking link for my pacakge please",
    ),
    "track_refund": (
        "Has my reimbursement cleared yet",
        "Any progress on the return credit",
    ),
}
UNRELATED_V2 = (
    "Suggest a name for my puppy",
    "How do I track a comet",
    "Sort numbers with JavaScript",
    "Describe the water cycle",
    "Translate this song into French",
    "What is a bank holiday",
    "Cancel a meeting in my calendar",
    "Write a book review about dinosaurs",
)
