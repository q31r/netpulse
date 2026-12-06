import socket
import struct
import threading

import netpulse as n
import pytest

WIN_OK = "Reply from 1.1.1.1: bytes=32 time=12ms TTL=57\n    Minimum = 12ms, Maximum = 12ms, Average = 12ms"
WIN_FAST = "Reply from 192.168.1.1: bytes=32 time<1ms TTL=64"
WIN_UNREACHABLE = "Reply from 192.168.1.5: Destination host unreachable.\n    Minimum = 0ms, Maximum = 0ms, Average = 0ms"
WIN_TIMEOUT = "Request timed out.\nPackets: Sent = 1, Received = 0, Lost = 1 (100% loss),"
LINUX_OK = "64 bytes from 1.1.1.1: icmp_seq=1 ttl=57 time=12.3 ms"


@pytest.mark.parametrize("text,expected", [(WIN_OK, 12.0), (WIN_FAST, 1.0), (WIN_UNREACHABLE, None),
                                           (WIN_TIMEOUT, None), (LINUX_OK, 12.3), ("", None)])
def test_parse_ping_output(text, expected):
    assert n.parse_ping_output(text) == expected


def test_build_dns_query_layout():
    qid, pkt = n.build_dns_query("example.com", qid=0x1234)
    assert qid == 0x1234
    assert struct.unpack(">HHHHHH", pkt[:12]) == (0x1234, 0x0100, 1, 0, 0, 0)
    assert pkt[12:] == b"\x07example\x03com\x00" + struct.pack(">HH", 1, 1)


def _udp_server(reply_id_ok=True):
    srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    srv.bind(("127.0.0.1", 0))

    def serve():
        data, addr = srv.recvfrom(512)
        qid = data[:2] if reply_id_ok else b"\x00\x00"
        srv.sendto(qid + b"\x81\x80" + data[4:], addr)
    threading.Thread(target=serve, daemon=True).start()
    return srv


def test_dns_query_success_and_failures():
    srv = _udp_server()
    try:
        ms = n.dns_query("127.0.0.1", port=srv.getsockname()[1], timeout=2)
        assert ms is not None and ms >= 0
    finally:
        srv.close()
    srv = _udp_server(reply_id_ok=False)
    try:
        assert n.dns_query("127.0.0.1", port=srv.getsockname()[1], timeout=1) is None
    finally:
        srv.close()
    assert n.dns_query("127.0.0.1", port=9, timeout=0.3) is None


def test_tcp_ping():
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    try:
        assert n.tcp_ping("127.0.0.1", port, timeout=2) is not None
    finally:
        srv.close()
    assert n.tcp_ping("127.0.0.1", port, timeout=0.5) is None
