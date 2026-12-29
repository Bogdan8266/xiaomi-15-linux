#!/usr/bin/env python3
import subprocess
import sys
import time

def run(cmd):
    return subprocess.check_output(["python3", "/home/bodya/pmos-dada/phone_cmd.py", cmd]).decode()

print("[*] Preparing system daemons and mounts for Lomiri...")
prep_cmd = """
# Ensure /debian mounts
mountpoint -q /debian/proc || mount -t proc proc /debian/proc
mountpoint -q /debian/sys || mount -t sysfs sys /debian/sys
mountpoint -q /debian/dev || mount --bind /dev /debian/dev
mountpoint -q /debian/dev/pts || mount -t devpts devpts /debian/dev/pts
mountpoint -q /debian/dev/shm || mount -t tmpfs tmpfs /debian/dev/shm
mountpoint -q /debian/run || mount --bind /rootfs/run /debian/run

# Permissions
chmod 666 /dev/dri/* /dev/input/* /sys/class/backlight/ae94000.dsi.0/brightness 2>/dev/null
mkdir -p /debian/run/user/1000
chown -R 1000:1000 /debian/run/user/1000
chmod 700 /debian/run/user/1000

# Kill existing compositors
killall -9 gnome-shell mutter phoc lomiri 2>/dev/null || true

# Start dbus & elogind if not running
if ! pgrep -f "dbus-daemon --system" >/dev/null; then
    rm -f /debian/run/dbus/pid /debian/run/dbus/system_bus_socket
    chroot /debian dbus-daemon --system --fork
    sleep 0.5
fi

if ! pgrep -f "elogind-daemon" >/dev/null; then
    rm -f /debian/run/elogind.pid
    chroot /debian /usr/libexec/elogind --daemon
    sleep 0.5
fi

# Enable backlight
echo 2514 > /sys/class/backlight/ae94000.dsi.0/brightness 2>/dev/null
"""
run(prep_cmd)
print("[*] Launching Lomiri Mobile Operating Environment...")

launch_cmd = "chroot /debian su - user -c /usr/local/bin/start-lomiri.sh"
subprocess.call(["python3", "/home/bodya/pmos-dada/phone_cmd.py", launch_cmd])
