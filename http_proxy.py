#!/usr/bin/env python3
import socket
import select
import threading
import sys

def handle_client(client_socket):
    remote = None
    try:
        request = b""
        client_socket.settimeout(10.0)
        while b"\r\n\r\n" not in request:
            chunk = client_socket.recv(4096)
            if not chunk:
                break
            request += chunk
        if not request:
            return

        first_line = request.split(b"\r\n")[0].decode(errors='ignore')
        parts = first_line.split()
        if len(parts) < 2:
            return
        
        method, url = parts[0], parts[1]

        if method == "CONNECT":
            # HTTPS tunneling
            if ":" in url:
                host, port_str = url.split(":", 1)
                port = int(port_str)
            else:
                host, port = url, 443
            remote = socket.create_connection((host, port), timeout=15)
            client_socket.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
            
            # Pipe data bidirectionally
            sockets = [client_socket, remote]
            while True:
                r, _, _ = select.select(sockets, [], [], 60)
                if not r:
                    break
                for s in r:
                    data = s.recv(32768)
                    if not data:
                        return
                    if s is client_socket:
                        remote.sendall(data)
                    else:
                        client_socket.sendall(data)
        else:
            # Plain HTTP proxy
            if url.startswith("http://"):
                url_no_scheme = url[7:]
                host_part = url_no_scheme.split("/")[0]
                if ":" in host_part:
                    host, port_str = host_part.split(":", 1)
                    port = int(port_str)
                else:
                    host = host_part
                    port = 80
            else:
                host = None
                port = 80
                for line in request.split(b"\r\n")[1:]:
                    if line.lower().startswith(b"host:"):
                        host_str = line.split(b":", 1)[1].strip().decode()
                        if ":" in host_str:
                            host, port_s = host_str.split(":", 1)
                            port = int(port_s)
                        else:
                            host = host_str
                        break

            if not host:
                return

            remote = socket.create_connection((host, port), timeout=15)
            remote.sendall(request)
            
            sockets = [client_socket, remote]
            while True:
                r, _, _ = select.select(sockets, [], [], 60)
                if not r:
                    break
                for s in r:
                    data = s.recv(32768)
                    if not data:
                        return
                    if s is client_socket:
                        remote.sendall(data)
                    else:
                        client_socket.sendall(data)
    except Exception:
        pass
    finally:
        if remote:
            try:
                remote.close()
            except Exception:
                pass
        try:
            client_socket.close()
        except Exception:
            pass

def main():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind(("0.0.0.0", 8888))
    server.listen(128)
    print("HTTP Proxy running on 0.0.0.0:8888", flush=True)
    while True:
        try:
            client, addr = server.accept()
            t = threading.Thread(target=handle_client, args=(client,), daemon=True)
            t.start()
        except Exception as e:
            print(f"Server accept error: {e}", file=sys.stderr, flush=True)

if __name__ == '__main__':
    main()
