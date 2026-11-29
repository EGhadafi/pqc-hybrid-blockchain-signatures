from Signatures.ecdsa import ECDSASignature
from Signatures.dilithium import DilithiumSignature
from Signatures.falcon import FalconSignature
from Signatures.sphincs import SPHINCSSignature

schemes = (
    ECDSASignature(),
    DilithiumSignature(),
    DilithiumSignature("ML-DSA-65"),
    DilithiumSignature("ML-DSA-87"),
    FalconSignature(),
    FalconSignature("Falcon-1024"),
    SPHINCSSignature(),
)

scheme_registry = {scheme.NAME: scheme for scheme in schemes}
