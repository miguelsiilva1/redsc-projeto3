#!/usr/bin/env python3
"""Cria uma cópia do backup XML da OPNsense sem segredos, pronta para o repositório.

Uso:  python3 sanitize.py config-opnsense-p3...xml config-backup.xml

Remove o conteúdo de: hashes de passwords, chaves privadas (certificados, WireGuard),
chaves de API, segredos OTP e chaves pré-partilhadas. Mantém a estrutura e todas as
regras/interfaces/aliases, que é o que interessa para avaliação.
"""
import re
import sys

SECRET_TAGS = [
    "password", "bcrypt-hash", "prv", "privkey", "privatekey", "pubkey_private",
    "apikeys", "key", "secret", "otp_seed", "psk", "pre-shared-key", "presharedkey",
    "authorizedkeys",
]

def sanitize(xml: str) -> tuple[str, int]:
    total = 0
    for tag in SECRET_TAGS:
        pattern = re.compile(rf"(<{tag}>)(?!\s*</{tag}>)(.*?)(</{tag}>)", re.S)
        xml, n = pattern.subn(r"\1REMOVIDO\3", xml)
        total += n
    return xml, total

if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    data = open(src, encoding="utf-8").read()
    clean, n = sanitize(data)
    open(dst, "w", encoding="utf-8").write(clean)
    print(f"{n} valores secretos removidos -> {dst}")
