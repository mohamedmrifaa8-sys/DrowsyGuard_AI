import socket
# Use car_link_wifi.send_state if that file exists next to this one,
# otherwise fall back to plain UDP using ESP_IP / ESP_PORT from config.py.
try:
    from car_link import send_state as _wifi_send
    TRANSPORT = "car_link_wifi"
except ImportError:
    _wifi_send = None
    TRANSPORT = "udp"

if _wifi_send is None:
    from config import ESP_IP, ESP_PORT


class CarLink:

    VALID = ("0", "1", "2", "3", "N")

    def __init__(self):

        self.sock = None

        if _wifi_send is None:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            print(f"[CAR LINK] UDP -> {ESP_IP}:{ESP_PORT}")
        else:
            print("[CAR LINK] using car_link_wifi.send_state")

    def send(self, state):

        if state not in self.VALID:
            state = "N"

        if _wifi_send is not None:
            _wifi_send(state)
            return

        try:
            self.sock.sendto(state.encode("ascii"), (ESP_IP, ESP_PORT))
        except OSError as exc:
            print(f"[UDP ERROR] {exc}")

    def close(self):

        if self.sock is not None:
            self.sock.close()