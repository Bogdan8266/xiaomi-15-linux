#!/usr/bin/env python3
import subprocess
import sys
import time

def run(cmd):
    return subprocess.check_output(["python3", "/home/bodya/pmos-dada/phone_cmd.py", cmd]).decode()

print("[*] Preparing system daemons and mounts for GPU Phosh...")
prep_cmd = """
# Ensure /debian mounts
mountpoint -q /debian/proc || mount -t proc proc /debian/proc
mountpoint -q /debian/sys || mount -t sysfs sys /debian/sys
mountpoint -q /debian/dev || mount --bind /dev /debian/dev
mountpoint -q /debian/dev/pts || mount -t devpts devpts /debian/dev/pts
mountpoint -q /debian/dev/shm || mount -t tmpfs tmpfs /debian/dev/shm
mountpoint -q /debian/run || mount --bind /rootfs/run /debian/run

# Permissions
chmod 666 /dev/dri/* /dev/input/* 2>/dev/null
mkdir -p /debian/run/user/1000
chown -R 1000:1000 /debian/run/user/1000
chmod 700 /debian/run/user/1000

# Start seatd if not running
if ! pgrep -f "seatd" >/dev/null; then
    rm -f /debian/run/seatd.sock /rootfs/run/seatd.sock
    seatd -u user -g root &
    sleep 0.5
fi

# Enable backlight
echo 2514 > /sys/class/backlight/ae94000.dsi.0/brightness 2>/dev/null
"""
run(prep_cmd)
print("[*] Launching Phosh (Wayland + Adreno 830 GPU accelerated)...")

launch_cmd = "chroot /debian su - user -c /usr/local/bin/start-phosh-gpu.sh"
subprocess.call(["python3", "/home/bodya/pmos-dada/phone_cmd.py", launch_cmd])
