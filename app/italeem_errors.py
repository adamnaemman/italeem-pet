"""Jenis ralat bertaip untuk iTa'LeEm.

Tujuan: bezakan "token mati" daripada "cookie mati" daripada "rangkaian putus"
supaya tool boleh melaporkan degradasi dengan tepat, bukan gagal senyap.
"""

from __future__ import annotations


class ItaleemError(RuntimeError):
    """Ralat asas untuk semua kegagalan iTa'LeEm."""


class ItaleemAuthError(ItaleemError):
    """Kredensial tidak sah atau sudah luput (token atau cookie)."""


class ItaleemTokenError(ItaleemAuthError):
    """Token web service ditolak / tiada."""


class ItaleemCookieError(ItaleemAuthError):
    """Sesi cookie tamat — ciri berasaskan HTML (attendance) tidak boleh dipakai."""


class ItaleemPermissionError(ItaleemError):
    """Token sah tetapi fungsi web service tidak dibenarkan untuk peranan ini."""


class ItaleemNetworkError(ItaleemError):
    """Masa tamat / sambungan putus."""


class ItaleemNotReady(ItaleemError):
    """Tool wujud dalam spesifikasi tetapi belum dilaksanakan."""
