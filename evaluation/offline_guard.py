"""Pytest plugin restricting Python network connections to loopback."""
import ipaddress
import socket

_connect = socket.socket.connect
_connect_ex = socket.socket.connect_ex
_resolve = socket.getaddrinfo


def local(host):
    if host in ('localhost', None):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def checked(method):
    def call(sock, address):
        if sock.family in (socket.AF_INET, socket.AF_INET6) and not local(address[0]):
            raise OSError('External network disabled for offline tests')
        return method(sock, address)
    return call


def resolve(host, *args, **kwargs):
    if not local(host):
        raise OSError('External DNS disabled for offline tests')
    return _resolve(host, *args, **kwargs)


socket.socket.connect = checked(_connect)
socket.socket.connect_ex = checked(_connect_ex)
socket.getaddrinfo = resolve
