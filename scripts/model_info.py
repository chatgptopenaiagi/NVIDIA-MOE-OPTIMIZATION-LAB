"""Inspect GGUF v2/v3 metadata without reading the model weights."""

from pathlib import Path
from math import prod
import struct

# GGML tensor type -> (elements per block, bytes per block). These are on-disk
# layouts in gguf-py/gguf/constants.py at upstream revision 5a09582d8.
TENSOR_BLOCKS = {
    0: (1, 4),  # F32
    1: (1, 2),  # F16
    2: (32, 18),  # Q4_0
    3: (32, 20),  # Q4_1
    6: (32, 22),  # Q5_0
    7: (32, 24),  # Q5_1
    8: (32, 34),  # Q8_0
    9: (32, 36),  # Q8_1
    10: (256, 84),  # Q2_K
    11: (256, 110),  # Q3_K
    12: (256, 144),  # Q4_K
    13: (256, 176),  # Q5_K
    14: (256, 210),  # Q6_K
    15: (256, 292),  # Q8_K
    16: (256, 66),  # IQ2_XXS
    17: (256, 74),  # IQ2_XS
    18: (256, 98),  # IQ3_XXS
    19: (256, 50),  # IQ1_S
    20: (32, 18),  # IQ4_NL
    21: (256, 110),  # IQ3_S
    22: (256, 82),  # IQ2_S
    23: (256, 136),  # IQ4_XS
    24: (1, 1),  # I8
    25: (1, 2),  # I16
    26: (1, 4),  # I32
    27: (1, 8),  # I64
    28: (1, 8),  # F64
    29: (256, 56),  # IQ1_M
    30: (1, 2),  # BF16
    34: (256, 54),  # TQ1_0
    35: (256, 66),  # TQ2_0
    39: (32, 17),  # MXFP4
    40: (64, 36),  # NVFP4
    41: (128, 18),  # Q1_0
    42: (64, 18),  # Q2_0
    43: (1, 1),  # F8_E4M3
}

SCALARS = {
    0: "B",
    1: "b",
    2: "H",
    3: "h",
    4: "I",
    5: "i",
    6: "f",
    7: "?",
    10: "Q",
    11: "q",
    12: "d",
}
TYPES = {
    0: "F32",
    1: "F16",
    2: "Q4_0",
    3: "Q4_1",
    7: "Q8_0",
    8: "Q5_0",
    9: "Q5_1",
    10: "Q2_K",
    11: "Q3_K_S",
    12: "Q3_K_M",
    13: "Q3_K_L",
    14: "Q4_K_S",
    15: "Q4_K_M",
    16: "Q5_K_S",
    17: "Q5_K_M",
    18: "Q6_K",
    19: "IQ2_XXS",
    20: "IQ2_XS",
    21: "Q2_K_S",
    22: "IQ3_XS",
    23: "IQ3_XXS",
    24: "IQ1_S",
    25: "IQ4_NL",
    26: "IQ3_S",
    27: "IQ3_M",
    28: "IQ2_S",
    29: "IQ2_M",
    30: "IQ4_XS",
    31: "IQ1_M",
    32: "BF16",
}


def inspect(path):
    path = Path(path)
    size = path.stat().st_size
    with path.open("rb") as f:

        def length(n):
            if n < 0 or n > size - f.tell():
                raise ValueError("Truncated GGUF field")

        def scalar(fmt):
            n = struct.calcsize("<" + fmt)
            length(n)
            return struct.unpack("<" + fmt, f.read(n))[0]

        def string(keep=False):
            n = scalar("Q")
            length(n)
            if keep and n <= 1024 * 1024:
                return f.read(n).decode("utf8", "strict")
            f.seek(n, 1)
            return None

        if f.read(4) != b"GGUF":
            raise ValueError("Missing GGUF header")
        version = scalar("I")
        if version not in (2, 3):
            raise ValueError(f"Unsupported GGUF version {version}")
        nt, nk = scalar("Q"), scalar("Q")
        if nk > 1_000_000 or nt > 10_000_000:
            raise ValueError("Unreasonable GGUF counts")
        meta = {}
        arrays = {}
        keys = []
        for _ in range(nk):
            key = string(True)
            if not key:
                raise ValueError("Invalid GGUF metadata key")
            keys.append(key)
            typ = scalar("I")
            if typ == 9:
                sub, count = scalar("I"), scalar("Q")
                arrays[key] = dict(element_type=sub, count=count)
                if sub == 8:
                    length(count * 8)
                    for i in range(count):
                        string()
                elif sub in SCALARS:
                    n = count * struct.calcsize("<" + SCALARS[sub])
                    length(n)
                    f.seek(n, 1)
                else:
                    raise ValueError(f"Unknown GGUF array type {sub}")
            elif typ == 8:
                value = string(
                    key in ("general.name", "general.architecture", "general.basename")
                )
                if value is not None:
                    meta[key] = value
            elif typ in SCALARS:
                meta[key] = scalar(SCALARS[typ])
            else:
                raise ValueError(f"Unknown GGUF metadata type {typ}")
        # Validate descriptors and data bounds without materializing any tensor.
        end_of_weights = 0
        for _ in range(nt):
            string()
            dims = scalar("I")
            if not 1 <= dims <= 4:
                raise ValueError("Invalid tensor rank")
            shape = [scalar("Q") for _ in range(dims)]
            if not all(shape):
                raise ValueError("Zero-sized tensor")
            tensor_type = scalar("I")
            offset = scalar("Q")
            if tensor_type not in TENSOR_BLOCKS:
                raise ValueError(f"Unsupported GGML tensor layout {tensor_type}")
            elements, block_bytes = TENSOR_BLOCKS[tensor_type]
            if shape[0] % elements:
                raise ValueError("Partial quantization block in tensor row")
            tensor_bytes = prod(shape) // elements * block_bytes
            end_of_weights = max(end_of_weights, offset + tensor_bytes)
        align = int(meta.get("general.alignment", 32))
        if align <= 0 or align & (align - 1):
            raise ValueError("Invalid GGUF alignment")
        data_start = (f.tell() + align - 1) // align * align
        if nt and data_start + end_of_weights > size:
            raise ValueError("Truncated tensor data")
    arch = meta.get("general.architecture")
    experts = meta.get(f"{arch}.expert_count")
    family = (
        "moe"
        if experts and experts > 1
        else "dense"
        if arch and meta.get(f"{arch}.block_count")
        else "unknown"
    )
    return dict(
        path=str(path.resolve()),
        name=meta.get("general.name", path.stem),
        architecture=arch,
        kind=family,
        quant=TYPES.get(
            meta.get("general.file_type"), f"type-{meta.get('general.file_type')}"
        ),
        bytes=size,
        version=version,
        tensors=nt,
        blocks=meta.get(f"{arch}.block_count"),
        experts=experts,
        active_experts=meta.get(f"{arch}.expert_used_count"),
        context=meta.get(f"{arch}.context_length"),
        metadata=meta,
        metadata_keys=keys,
        arrays=arrays,
    )
