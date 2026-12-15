#!/usr/bin/env python3
"""Mide cuánto tarda Dovecot en dar los contadores de todas las carpetas de los usuarios conectados."""
import subprocess, time
us = [l.strip() for l in open("/root/usuarios-medicion.txt") if l.strip()]
t = []; carpetas = 0
for u in us:
    a = time.monotonic()
    r = subprocess.run(["doveadm", "mailbox", "status", "-u", u, "messages unseen uidnext", "*"], capture_output=True, text=True)
    t.append(time.monotonic() - a); carpetas += len(r.stdout.splitlines())
t.sort()
hora = time.strftime("%H:%M:%S")
print(f"{hora} usuarios={len(us)} carpetas={carpetas} total={sum(t):.2f}s mediana={t[len(t)//2]*1000:.0f}ms max={t[-1]*1000:.0f}ms")
