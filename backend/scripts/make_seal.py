"""Makes the production seal (PKCS#12): our own authority and the certificate it issues to seal the PDFs.

Free: any later change to a PDF is detected, but Adobe Reader shows an unknown signer until a certificate is bought.
The password is read from SS_SEAL_P12_PASSWORD. Usage: python scripts/make_seal.py --out seal.p12 --org SOON
"""
import argparse
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import BestAvailableEncryption, pkcs12
from cryptography.x509.oid import NameOID


def _name(org: str, common: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COUNTRY_NAME, "CI"), x509.NameAttribute(NameOID.ORGANIZATION_NAME, org),
                      x509.NameAttribute(NameOID.COMMON_NAME, common)])


def _cert(subject: x509.Name, issuer: x509.Name, public_key, signing_key, *, ca: bool, years: int) -> x509.Certificate:
    now = datetime.now(UTC)
    usage = {k: False for k in ("key_encipherment", "data_encipherment", "key_agreement", "encipher_only", "decipher_only")}
    return (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(public_key)
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(minutes=5))
            .not_valid_after(now + timedelta(days=years * 365))
            .add_extension(x509.BasicConstraints(ca=ca, path_length=0 if ca else None), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=not ca, content_commitment=not ca, key_cert_sign=ca, crl_sign=ca, **usage),
                           critical=True)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(public_key), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(signing_key.public_key()), critical=False)
            .sign(signing_key, hashes.SHA256()))


def make_p12(password: str, org: str) -> bytes:
    """The authority's key is thrown away: nobody can issue another certificate in its name."""
    ca_key, key = (rsa.generate_private_key(public_exponent=65537, key_size=3072) for _ in range(2))
    authority = _name(org, "Soon Sign Autorité")
    ca = _cert(authority, authority, ca_key.public_key(), ca_key, ca=True, years=20)
    leaf = _cert(_name(org, "Soon Sign"), authority, key.public_key(), ca_key, ca=False, years=10)
    return pkcs12.serialize_key_and_certificates(b"soon-sign", key, leaf, [ca], BestAvailableEncryption(password.encode()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--org", default="SOON")
    args = parser.parse_args()
    password = os.environ.get("SS_SEAL_P12_PASSWORD", "")
    if len(password) < 16:
        sys.exit("SS_SEAL_P12_PASSWORD : au moins 16 caractères")
    with open(args.out, "xb") as f:  # never replaces an existing seal
        f.write(make_p12(password, args.org))
    print(f"Sceau écrit dans {args.out}")


if __name__ == "__main__":
    main()
