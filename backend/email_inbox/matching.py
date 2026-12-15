"""Match an inbound sender address to an existing crmapp Contact/Account (voice/resolve.py pattern)."""


def match_contact_account(address):
    from crmapp.models import Account, Contact

    contact = Contact.objects.filter(email__iexact=address).select_related('account').first()
    if contact:
        return contact, contact.account
    account = Account.objects.filter(email__iexact=address).first()
    return None, account
