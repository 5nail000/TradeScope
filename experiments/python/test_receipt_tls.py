"""Local TLS control. No sockets or long-lived private keys. Optional cryptography dependency."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import ssl
from tempfile import TemporaryDirectory
import unittest


def handshake(client, server, name):
    ci,co,si,so = (ssl.MemoryBIO() for _ in range(4))
    c = client.wrap_bio(ci,co,server_hostname=name)
    s = server.wrap_bio(si,so,server_side=True)
    for _ in range(10):
        for peer,src,dst in ((c,co,si),(s,so,ci)):
            try:
                peer.do_handshake()
            except ssl.SSLWantReadError:
                pass
            if src.pending:
                dst.write(src.read())
        if c.version() and s.version():
            return c.version()
    raise AssertionError("Handshake incomplete")


class ReceiptTlsTests(unittest.TestCase):
    def test_correct_trust_but_wrong_name(self):
        try:
            from cryptography import x509
            from cryptography.hazmat.primitives import hashes,serialization
            from cryptography.hazmat.primitives.asymmetric import ec
        except ImportError:
            self.skipTest("cryptography required for ephemeral test certificate")
        name = "receiver.test"
        key = ec.generate_private_key(ec.SECP256R1())
        subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,name)])
        now = datetime.now(timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(minutes=10))
                .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]),critical=False)
                .sign(key,hashes.SHA256()))
        pem = cert.public_bytes(serialization.Encoding.PEM)
        server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        with TemporaryDirectory() as temp:
            path = Path(temp)/"ephemeral.pem"
            path.write_bytes(pem+key.private_bytes(serialization.Encoding.PEM,
                             serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
            server.load_cert_chain(str(path))
        client = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        client.load_verify_locations(cadata=pem.decode())
        self.assertTrue(handshake(client,server,name))
        with self.assertRaises(ssl.SSLCertVerificationError) as error:
            handshake(client,server,"other.test")
        self.assertIn("other.test",str(error.exception))
