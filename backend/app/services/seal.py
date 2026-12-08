import io

from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.sign import signers
from pyhanko.sign.fields import MDPPerm, SigSeedSubFilter


def seal(pdf: bytes, *, p12: bytes, password: str, reason: str = "Document signé avec Soon Sign") -> bytes:
    """PAdES B-B certification seal, invisible field. DocMDP 'no changes': any later revision breaks docmdp.
    No TSA timestamp yet (configurable later)."""
    signer = signers.SimpleSigner.load_pkcs12_data(p12, other_certs=[], passphrase=password.encode())
    meta = signers.PdfSignatureMetadata(field_name="SceauSoonSign", reason=reason, subfilter=SigSeedSubFilter.PADES,
                                        certify=True, docmdp_permissions=MDPPerm.NO_CHANGES)
    writer = IncrementalPdfFileWriter(io.BytesIO(pdf), strict=False)
    return signers.PdfSigner(meta, signer).sign_pdf(writer).getvalue()
