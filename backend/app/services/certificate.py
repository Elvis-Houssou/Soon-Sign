import io
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.frdates import abidjan
from app.models import Document, Event, Signer, Tenant


def mask_phone(raw: str | None) -> str:
    from app.services.verify import mask_phone as m  # verify imports this module: imported late
    return m(raw)

LEVELS = {"simple": "Simple (lien personnel)", "advanced": "Avancé (identité vérifiée avant l'ouverture du document)"}
MODES = {"approval": "Lu et approuvé", "read_required": "Lu et approuvé, lecture complète obligatoire",
         "receipt": "Accusé de réception"}
METHODS = {"email_code": "code à usage unique envoyé par email", "sms_code": "code à usage unique envoyé par SMS",
           "whatsapp_code": "code à usage unique envoyé par WhatsApp",
           "phone_match": "confirmation du numéro de téléphone"}
EVENTS = {"created": "Création du document", "sent": "Envoi pour signature", "reminded": "Relance",
          "opened": "Ouverture du lien de signature", "page_viewed": "Lecture d'une page",
          "otp_sent": "Envoi du code de vérification", "otp_verified": "Code de vérification validé",
          "identity_verified": "Identité vérifiée",
          "signed": "Signature", "refused": "Refus", "cancelled": "Annulation",
          "completed": "Document finalisé et scellé", "trashed": "Mise en corbeille", "restored": "Restauration",
          "moved": "Classement dans un dossier"}


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain}"


def gmt(dt: datetime | None) -> str:
    return abidjan(dt).strftime("%d/%m/%Y %H:%M GMT") if dt else "—"


def _t(value) -> str:
    # Built-in Helvetica only encodes cp1252: unencodable characters become '?' instead of breaking the PDF.
    return escape(str(value).encode("cp1252", "replace").decode("cp1252"))


def certificate_pdf(document: Document, signers: list[Signer], events: list[Event], final_sha256: str,
                    tenant: Tenant, sent_sha256: str) -> bytes:
    styles = getSampleStyleSheet()
    h1, h2, body = styles["Title"], styles["Heading2"], styles["BodyText"]
    h1.textColor = HexColor("#6E3FA3")
    small = styles["Code"]
    p = lambda text, style=body: Paragraph(text, style)  # noqa: E731
    by_signer: dict = {}
    for e in events:
        by_signer.setdefault((e.signer_id, e.type), e)  # first event of each type per signer
    names = {s.id: s.full_name for s in signers}
    completed = by_signer.get((None, "completed"))

    story = [p("Certificat de preuve", h1),
             p(f"<b>Document :</b> {_t(document.title)}"), p(f"<b>Référence :</b> {_t(document.ref)}"),
             p(f"<b>Entreprise :</b> {_t(tenant.name)}"), p(f"<b>Mode :</b> {_t(MODES.get(document.mode, document.mode))}"),
             p(f"<b>Finalisé le :</b> {gmt(completed and completed.created_at)}"),
             p("Signataires", h2)]
    for s in signers:
        signed = by_signer.get((s.id, "signed"))
        data = signed.data if signed else {}
        viewed, total = len(data.get("pages_viewed", [])), data.get("page_count", 0)
        if data.get("mode", document.mode) == "receipt":
            reading = f"a accusé réception du document ({viewed} page{'s' if viewed > 1 else ''} lue{'s' if viewed > 1 else ''} avant de signer)"
        else:
            reading = (f"a signé sans lire toutes les pages ({viewed} sur {total})" if viewed < total
                       else f"a lu les {total} pages")
        verified = by_signer.get((s.id, "identity_verified"))
        # a signer reached by email and by phone passed two checks at the same moment
        proofs = [e.data for e in events if verified and e.signer_id == s.id and e.type == "identity_verified"
                  and e.created_at == verified.created_at]
        otp = by_signer.get((s.id, "otp_verified"))  # documents signed before verification at opening
        contact = mask_email(s.email) if s.email else f"téléphone {mask_phone(s.phone)}"
        story += [p(f"<b>{_t(s.full_name)}</b> ({_t(contact)})"),
                  p(f"Niveau : {_t(LEVELS.get(data.get('level', document.signature_level), ''))}")]
        if "full_name" in data:  # typed by the signer when signing, as stamped on the PDF
            story.append(p(f"Nom déclaré : {_t(data['full_name'])} — Lieu : {_t(data.get('place', '—'))}"))
        if verified:
            how = " et par ".join(f"{METHODS.get(d.get('method'), '')} ({d.get('target', '')})" for d in proofs)
            story.append(p(f"Identité vérifiée le {gmt(verified.created_at)} par {_t(how)}"))
        elif otp:
            sent_to = f" (code envoyé à {_t(otp.data['email'])})" if otp.data and otp.data.get("email") else ""
            story.append(p(f"Code de vérification validé le {gmt(otp.created_at)}{sent_to}"))
        story += [p(f"Lecture : {reading}"), p(f"Signé le {gmt(signed and signed.created_at)}"),
                  p(f"Adresse IP : {_t(signed.ip if signed else '—')} — Appareil : "
                    f"{_t(signed.user_agent if signed and signed.user_agent else '—')}"),
                  Spacer(1, 3 * mm)]
    story += [p("Empreinte SHA-256 du document envoyé pour signature", h2), p(sent_sha256, small),
              p("Empreinte SHA-256 du document final", h2), p(final_sha256, small), p("Chronologie", h2)]
    for e in events:
        who = f" – {_t(names[e.signer_id])}" if e.signer_id in names else ""
        page = f" {e.data['page']}" if e.type == "page_viewed" and e.data else ""
        ip = f" – IP {_t(e.ip)}" if e.ip else ""
        story.append(p(f"{gmt(e.created_at)} : {_t(EVENTS.get(e.type, e.type))}{page}{who}{ip}"))
    story.append(p("Certificat généré par Soon Sign.", styles["Italic"]))

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, title="Certificat de preuve", author="Soon Sign",
                      leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm).build(story)
    return buf.getvalue()
