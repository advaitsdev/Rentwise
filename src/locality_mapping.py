
"""Neighbouring locality configuration for RentWise."""

LOCALITY_NEIGHBORS = {
    "Whitefield": ["Marathahalli", "KR Puram"],
    "KR Puram": ["Whitefield"],
    "Marathahalli": ["Whitefield", "Bellandur", "Sarjapur Road"],
    "Bellandur": ["Marathahalli", "Sarjapur Road", "HSR Layout"],
    "Sarjapur Road": ["Marathahalli", "Bellandur", "HSR Layout"],
    "HSR Layout": ["Bellandur", "Sarjapur Road", "Koramangala"],
    "Koramangala": ["HSR Layout", "Indiranagar"],
    "Indiranagar": ["Koramangala"],
    "Sarjapur": ["Sarjapur Road"],
    "Electronic City": [],
    "Hebbal": [],
}
