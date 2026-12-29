#!/usr/bin/env python3
import os
import socket
import subprocess
import sys
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PMOS_DIR = os.environ.get("PMOS_DIR", SCRIPT_DIR)
PHONE_CMD = os.path.join(SCRIPT_DIR, "phone_cmd.py")
PHONE_IP = "172.16.42.1"
HOST_IP = "172.16.42.2"
TELNET_PORT = 23
HTTP_PORT = 8000


def _first_existing(candidates):
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return candidates[0]


BOOT_IMG = _first_existing([
    os.environ.get("BOOT_IMG", ""),
    os.path.join(PMOS_DIR, "boot-dada-mainline-camera.img"),
    os.path.join(PMOS_DIR, "boot-dada-mainline-step1-final.img"),
    os.path.join(SCRIPT_DIR, "..", "dada-mainline", "boot-dada-mainline-camera.img"),
    os.path.join(SCRIPT_DIR, "..", "dada-mainline", "boot-dada-mainline-step1-final.img"),
])
ROOTFS_TAR_ZST = _first_existing([
    os.environ.get("ROOTFS_TAR_ZST", ""),
    os.path.join(PMOS_DIR, "debian_lomiri_bundle.tar.zst"),
])
ALPINE_MOBILE_TAR_ZST = _first_existing([
    os.environ.get("ALPINE_MOBILE_TAR_ZST", ""),
    os.path.join(PMOS_DIR, "alpine_gnome_mobile_bundle.tar.gz"),
    os.path.join(PMOS_DIR, "alpine_gnome_mobile_bundle.tar.zst"),
])

def check_http_server():
    """Ensure HTTP server is running on port 8000 to serve files."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1.0)
    try:
        s.connect(("127.0.0.1", HTTP_PORT))
        s.close()
        return True
    except:
        pass
    print("▶ Запуск локального HTTP-сервера на порту 8000...")
    subprocess.Popen(
        ["python3", "-m", "http.server", str(HTTP_PORT), "--bind", "0.0.0.0", "--directory", PMOS_DIR],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )
    time.sleep(1)
    return True

def is_phone_in_stage2():
    """Check if Stage 2 telnet is responding."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1.0)
    try:
        s.connect((PHONE_IP, TELNET_PORT))
        s.close()
        return True
    except:
        return False

def get_kernel_version():
    """Query running kernel version via telnet."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(2.0)
        s.connect((PHONE_IP, TELNET_PORT))
        time.sleep(0.1)
        s.recv(1024)
        s.sendall(b"uname -r\n")
        time.sleep(0.3)
        res = s.recv(1024).decode(errors="replace")
        s.close()
        for line in res.splitlines():
            line = line.strip()
            if "7.3" in line or "6.6" in line:
                return line
        return res.strip()
    except:
        return "unknown"

def check_fastboot():
    try:
        out = subprocess.check_output(["fastboot", "devices"], stderr=subprocess.DEVNULL).decode()
        return bool(out.strip())
    except:
        return False

def check_adb():
    try:
        out = subprocess.check_output(["adb", "devices"], stderr=subprocess.DEVNULL).decode()
        lines = [l for l in out.splitlines()[1:] if l.strip() and "offline" not in l]
        return bool(lines)
    except:
        return False

def telnet_cmd(cmd):
    return subprocess.check_output([sys.executable, PHONE_CMD, cmd]).decode()

def _stream_file_to_phone(path, port=1338):
    """Stream a tarball to the phone over TCP without requiring netcat."""
    if path.endswith((".tar.gz", ".tgz")):
        with socket.create_connection((PHONE_IP, port), timeout=30) as sock, open(path, "rb") as f:
            sock.settimeout(60)
            while True:
                chunk = f.read(1024 * 1024)
                if not chunk:
                    break
                sock.sendall(chunk)
    else:
        proc = subprocess.Popen(["zstd", "-dc", path], stdout=subprocess.PIPE)
        try:
            with socket.create_connection((PHONE_IP, port), timeout=30) as sock:
                sock.settimeout(60)
                while True:
                    chunk = proc.stdout.read(1024 * 1024)
                    if not chunk:
                        break
                    sock.sendall(chunk)
        finally:
            if proc.stdout:
                proc.stdout.close()
            rc = proc.wait()
            if rc != 0:
                raise RuntimeError(f"zstd failed with exit code {rc}")

def ensure_tar_zst_rootfs(target_dir, marker_file, tar_zst_path, tmpfs_size, label):
    """Ensure a rootfs bundle is mounted on tmpfs and unpacked on the phone."""
    print(f"▶ Перевірка стану {label} в оперативній пам'яті...")
    try:
        out = telnet_cmd(f"test -f {target_dir}{marker_file} && echo __ROOTFS_OK_$(echo YES)")
        if "__ROOTFS_OK_YES" in out:
            print(f"✓ {label} вже готовий у RAM!")
            return True
    except:
        pass

    if not os.path.isfile(tar_zst_path):
        raise FileNotFoundError(
            f"Rootfs bundle not found: {tar_zst_path}\n"
            f"Download it from GitHub Releases into {PMOS_DIR} or pass the path via env var."
        )

    print(f"▶ Розгортання {label} у tmpfs ({tmpfs_size})...")
    telnet_cmd(f"mkdir -p {target_dir} && (mountpoint -q {target_dir} || mount -t tmpfs -o size={tmpfs_size} tmpfs {target_dir})")

    tar_flags = "-xzC" if tar_zst_path.endswith((".tar.gz", ".tgz")) else "-xC"
    rx_cmd = [
        sys.executable,
        PHONE_CMD,
        f"killall nc 2>/dev/null || true; nc -l -p 1338 -e /bin/tar {tar_flags} {target_dir}",
        "900",
    ]
    rx_proc = subprocess.Popen(rx_cmd)
    time.sleep(1.5)

    _stream_file_to_phone(tar_zst_path, port=1338)
    rx_proc.wait(timeout=900)
    print(f"✓ {label} успішно завантажено та розпаковано в RAM!")
    return True

def ensure_debian_rootfs():
    """Ensure Debian Sid rootfs with GPU drivers and Lomiri is deployed on phone tmpfs."""
    return ensure_tar_zst_rootfs(
        "/debian",
        "/usr/local/bin/start-lomiri.sh",
        ROOTFS_TAR_ZST,
        "6G",
        "Debian Sid + Lomiri/Phosh + Adreno 830",
    )

def ensure_alpine_rootfs():
    """Ensure Alpine Edge + postmarketOS GNOME Mobile rootfs is deployed on phone tmpfs."""
    return ensure_tar_zst_rootfs(
        "/rootfs",
        "/usr/local/bin/launch-gnome-mobile.sh",
        ALPINE_MOBILE_TAR_ZST,
        "5G",
        "Alpine Edge + postmarketOS GNOME Mobile 48",
    )

def setup_alpine_environment():
    """Setup virtual filesystem mounts, modules, and firmware links for Alpine GNOME Mobile."""
    print("▶ Налаштування монтувань, модулів, прошивок та годинника для GNOME Mobile...")
    now_str = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
    setup_script = f"""
date -s "{now_str}" 2>/dev/null || true
mkdir -p /rootfs/proc /rootfs/sys /rootfs/dev /rootfs/dev/pts /rootfs/dev/shm /rootfs/run /rootfs/tmp /rootfs/lib/modules /system /lib/firmware/qcom
chmod 1777 /rootfs/tmp
ln -sfn /lib /system/lib
[ -d /rootfs/lib/firmware/qcom/sm8750 ] && [ ! -e /lib/firmware/qcom/sm8750 ] && ln -sfn /rootfs/lib/firmware/qcom/sm8750 /lib/firmware/qcom/sm8750
mountpoint -q /rootfs/proc || mount -t proc proc /rootfs/proc
mountpoint -q /rootfs/sys || mount -t sysfs sys /rootfs/sys
mountpoint -q /rootfs/dev || mount --bind /dev /rootfs/dev
mountpoint -q /rootfs/dev/pts || mount -t devpts devpts /rootfs/dev/pts
mountpoint -q /rootfs/dev/shm || mount -t tmpfs tmpfs /rootfs/dev/shm
mountpoint -q /rootfs/lib/modules || mount --bind /lib/modules /rootfs/lib/modules
modprobe qcom_q6v5_pas 2>/dev/null || true
modprobe ath12k 2>/dev/null || true
modprobe ath12k_wifi7 2>/dev/null || true
modprobe cambistmclkcc_sm8750 2>/dev/null || true
modprobe camcc_sm8750 2>/dev/null || true
modprobe i2c_qcom_cci 2>/dev/null || true
modprobe ov32b40 2>/dev/null || true
modprobe qcom_camss 2>/dev/null || true
for g in /sys/devices/system/cpu/cpufreq/policy*/scaling_governor; do [ -f "$g" ] && echo schedutil > "$g" 2>/dev/null || true; done
"""
    telnet_cmd(setup_script)

def setup_debian_environment():
    """Setup mounts, permissions and daemons for hardware-accelerated GUI."""
    print("▶ Налаштування системних служб та прав доступу DRM/KMS...")
    setup_script = """
mkdir -p /rootfs/run /debian/run
mountpoint -q /debian/proc || mount -t proc proc /debian/proc
mountpoint -q /debian/sys || mount -t sysfs sys /debian/sys
mountpoint -q /debian/dev || mount --bind /dev /debian/dev
mountpoint -q /debian/dev/pts || mount -t devpts devpts /debian/dev/pts
mountpoint -q /debian/dev/shm || mount -t tmpfs tmpfs /debian/dev/shm
mountpoint -q /debian/run || mount --bind /rootfs/run /debian/run

chmod 666 /dev/dri/* /dev/input/* /sys/class/backlight/ae94000.dsi.0/brightness 2>/dev/null
mkdir -p /debian/run/user/1000
chown -R 1000:1000 /debian/run/user/1000
chmod 700 /debian/run/user/1000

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

if ! pgrep -f "seatd" >/dev/null; then
    rm -f /debian/run/seatd.sock /rootfs/run/seatd.sock
    seatd -u user -g root &
    sleep 0.5
fi

echo 2514 > /sys/class/backlight/ae94000.dsi.0/brightness 2>/dev/null
"""
    telnet_cmd(setup_script)

def main():
    print("===================================================================")
    print("   🚀 Xiaomi 15 (dada) — Mainline Linux 7.3 + Adreno 830 GPU       ")
    print("===================================================================")
    check_http_server()

    if is_phone_in_stage2():
        kver = get_kernel_version()
        print(f"✓ Телефон у мережі (172.16.42.1). Поточне ядро: {kver}")
        if "7.3" not in kver:
            print("⚠️ УВАГА: Зараз запущено старе GKI ядро 6.6 (без вбудованого драйвера тачскріна).")
            print("   Для роботи тачскріна та GPU потрібне Mainline-ядро 7.3-rc5!")
            print("⏳ Очікування переходу у Fastboot...")
            for _ in range(45):
                if check_fastboot():
                    break
                time.sleep(1)

    if not is_phone_in_stage2() and not os.path.isfile(BOOT_IMG):
        print(f"❌ Boot image not found: {BOOT_IMG}")
        print("   Download boot-dada-mainline-camera.img (or boot-dada-mainline-step1-final.img)")
        print(f"   from GitHub Releases into {PMOS_DIR}, or set the BOOT_IMG environment variable.")
        sys.exit(1)

    if check_fastboot():
        print(f"▶ Знайдено Fastboot! Завантажуємо Mainline Linux ({os.path.basename(BOOT_IMG)})...")
        subprocess.run(["fastboot", "boot", BOOT_IMG], check=True)
        print("▶ Завантаження ядра в оперативну пам'ять... Очікуємо старт системи (~15-20 сек)...")
    elif check_adb():
        print("▶ Телефон у системі Android (ADB). Перезавантажуємо у Fastboot...")
        subprocess.run(["adb", "reboot", "bootloader"], check=True)
        time.sleep(4)
        if check_fastboot():
            print(f"▶ Завантажуємо Mainline Linux ({os.path.basename(BOOT_IMG)})...")
            subprocess.run(["fastboot", "boot", BOOT_IMG], check=True)
    elif not is_phone_in_stage2():
        print("⏳ Очікування підключення телефону...")
        found = False
        for _ in range(30):
            if is_phone_in_stage2():
                found = True
                break
            if check_fastboot():
                print(f"▶ Знайдено Fastboot пристрій! Завантажуємо Mainline Linux ({os.path.basename(BOOT_IMG)})...")
                subprocess.run(["fastboot", "boot", BOOT_IMG], check=True)
                found = True
                break
            time.sleep(1)
        if not found:
            print("❌ Телефон не знайдено за 30 секунд. Спробуйте ще раз.")
            sys.exit(1)

    print("▶ Очікування готовності мережі 172.16.42.1:23...")
    connected = False
    for _ in range(40):
        if is_phone_in_stage2():
            connected = True
            break
        time.sleep(1)

    if not connected:
        print("❌ Не вдалося підключитися до 172.16.42.1:23.")
        sys.exit(1)

    kver = get_kernel_version()
    print(f"✓ З'єднання встановлено! Ядро: {kver}")

    # Keepalive
    try:
        s = socket.socket()
        s.settimeout(2.0)
        s.connect((PHONE_IP, TELNET_PORT))
        s.sendall(b"touch /tmp/keep\n")
        s.close()
    except:
        pass

    print("\n-------------------------------------------------------------------")
    print("Оберіть мобільне графічне середовище для запуску:")
    print("  [1] Lomiri (Ubuntu Touch OS — нативний мобільний UI, жести, клавіатура) [За замовчуванням]")
    print("  [2] Phosh Mobile (Purism Pure Wayland Shell + GPU Adreno 830)")
    print("  [3] GNOME Mobile (postmarketOS GNOME Shell Mobile 48 + жести + GPU Adreno 830)")
    print("-------------------------------------------------------------------")
    
    choice = "1"
    try:
        import select
        print("Введіть 1, 2 або 3 (автозапуск Lomiri через 5 сек): ", end="", flush=True)
        r, _, _ = select.select([sys.stdin], [], [], 5.0)
        if r:
            user_input = sys.stdin.readline().strip()
            if user_input in ("1", "2", "3"):
                choice = user_input
        print()
    except:
        pass

    # Kill any previous compositor
    telnet_cmd("killall -9 gnome-shell mutter phoc lomiri fake-gdm-dbus.py 2>/dev/null || true")

    if choice == "3":
        ensure_alpine_rootfs()
        setup_alpine_environment()
        print("🚀 Запуск postmarketOS GNOME Mobile (Phone Adaptivity + Adreno 830)...")
        launch_cmd = "setsid chroot /rootfs /usr/local/bin/launch-gnome-mobile.sh >/rootfs/tmp/launch.log 2>&1 </dev/null &"
    elif choice == "2":
        ensure_debian_rootfs()
        setup_debian_environment()
        print("🚀 Запуск Phosh Mobile (GPU Accelerated Adreno 830)...")
        launch_cmd = "chroot /debian su - user -c /usr/local/bin/start-phosh-gpu.sh"
    else:
        ensure_debian_rootfs()
        setup_debian_environment()
        print("🚀 Запуск Lomiri (Ubuntu Touch OS + GPU Accelerated Adreno 830)...")
        launch_cmd = "chroot /debian su - user -c /usr/local/bin/start-lomiri.sh"

    print("📱 Графічна сесія активна на екрані Xiaomi 15!")
    subprocess.call([sys.executable, PHONE_CMD, launch_cmd])

if __name__ == "__main__":
    main()
