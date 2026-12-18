"""Mark a REAL, already registered person as an expert, after checking their qualifications.
Usage: python make_expert.py email "Qualifications" "Specialization"
"""
import sys
from db import get_connection

if len(sys.argv) != 4:
    sys.exit(__doc__)
email, credentials, specialization = sys.argv[1:]
conn = get_connection()
cur = conn.execute(
    "UPDATE users SET role='expert', expert_verified=1, expert_credentials=?, "
    "expert_specialization=? WHERE lower(email)=lower(?)",
    (credentials, specialization, email),
)
conn.commit()
conn.close()
print("Expert added. They must log in again." if cur.rowcount else "No user with that email.")
