#!/usr/bin/env python3
import os
import sys
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

PACKAGES = [
    "lomiri",
    "mir-platform-graphics-gbm-kms",
    "lomiri-keyboard",
    "lomiri-keyboard-english",
    "lomiri-keyboard-ukrainian",
    "lomiri-terminal-app",
    "lomiri-calculator-app",
    "lomiri-filemanager-app",
    "lomiri-system-settings",
    "debian-lomiri-default-settings",
]

CACHE_DIR = "/home/bodya/pmos-dada/deb_cache"
os.makedirs(CACHE_DIR, exist_ok=True)

print("Step 1: Fetching Lomiri package URIs from phone...")
cmd = f"chroot /debian apt-get --print-uris --no-install-recommends install {' '.join(PACKAGES)}"
out = subprocess.check_output(["python3", "/home/bodya/pmos-dada/phone_cmd.py", cmd]).decode()

uris = []
for line in out.splitlines():
    line = line.strip()
    if line.startswith("'http://") or line.startswith("'https://"):
        parts = line.split()
        if len(parts) >= 3:
            url = parts[0].strip("'")
            filename = parts[1]
            size = int(parts[2])
            uris.append((url, filename, size))

print(f"Total packages to fetch: {len(uris)} ({sum(s for _, _, s in uris) / 1024 / 1024:.1f} MB)")

def download_one(item):
    url, filename, size = item
    target = os.path.join(CACHE_DIR, filename)
    if os.path.exists(target) and os.path.getsize(target) == size:
        return True
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Debian APT-HTTP/1.3'})
        with urllib.request.urlopen(req, timeout=30) as resp, open(target, 'wb') as f:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                f.write(chunk)
        return True
    except Exception as e:
        print(f"Failed {filename}: {e}", file=sys.stderr)
        return False

print("Step 2: Downloading packages in parallel on host...")
with ThreadPoolExecutor(max_workers=24) as pool:
    futures = [pool.submit(download_one, item) for item in uris]
    done = 0
    for f in as_completed(futures):
        if f.result():
            done += 1
            if done % 50 == 0 or done == len(uris):
                print(f"Downloaded {done}/{len(uris)} packages...")

print("Step 3: Creating tarball of Lomiri deb packages...")
tar_path = "/home/bodya/pmos-dada/lomiri_debs.tar"
if os.path.exists(tar_path):
    os.remove(tar_path)

# Only package files matching uris
with open("/home/bodya/pmos-dada/lomiri_list.txt", "w") as f:
    for _, fn, _ in uris:
        f.write(fn + "\n")

subprocess.check_call(f"tar -cf {tar_path} -C {CACHE_DIR} -T /home/bodya/pmos-dada/lomiri_list.txt", shell=True)
tar_size = os.path.getsize(tar_path) / 1024 / 1024
print(f"Tarball created: {tar_size:.1f} MB in {tar_path}")

print("Step 4: Downloading & extracting debs on phone...")
fetch_cmd = "wget -O /debian/lomiri_debs.tar http://172.16.42.2:8000/lomiri_debs.tar && tar -xf /debian/lomiri_debs.tar -C /debian/var/cache/apt/archives/ && rm /debian/lomiri_debs.tar"
subprocess.check_call(["python3", "/home/bodya/pmos-dada/phone_cmd.py", fetch_cmd])
print("Debs transferred and unpacked into /debian/var/cache/apt/archives!")

print("Step 5: Installing packages inside Debian chroot...")
install_cmd = f"chroot /debian apt-get install -y --no-install-recommends {' '.join(PACKAGES)} && chroot /debian apt-get clean"
subprocess.check_call(["python3", "/home/bodya/pmos-dada/phone_cmd.py", install_cmd])
print("Lomiri packages installed successfully!")

if os.path.exists(tar_path):
    os.remove(tar_path)
print("Done!")
