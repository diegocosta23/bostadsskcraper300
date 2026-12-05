"""Swedish message drafts. This module has no sending capability."""

from __future__ import annotations


def landlord_intro(*, name: str, area: str, rooms: str, move_in: str, introduction: str) -> str:
    """Prepare an editable first-contact draft from user-provided details."""
    return (
        f"Hej {name.strip() or 'där'},\n\n"
        f"Jag kontaktar er eftersom jag söker bostad i {area.strip() or '[område]'}. "
        f"Jag är intresserad av en bostad med {rooms.strip() or '[antal]'} rum och önskar "
        f"flytta in {move_in.strip() or '[önskat datum]'}.\n\n"
        f"{introduction.strip() or '[Skriv en kort presentation här]'}\n\n"
        "Berätta gärna om bostaden fortfarande är aktuell och hur nästa steg ser ut.\n\n"
        "Vänliga hälsningar,\n[Ditt namn]"
    )


def referral_thanks(*, name: str, context: str) -> str:
    """Create a thank-you draft for a personal introduction or housing tip."""
    return (
        f"Hej {name.strip() or '[namn]'},\n\n"
        f"Tack för att du tänkte på mig och delade {context.strip() or 'tipset'}. "
        "Jag följer upp det själv och återkommer om jag behöver mer information.\n\n"
        "Vänliga hälsningar,\n[Ditt namn]"
    )
