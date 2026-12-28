from pathlib import Path
from lab.store import Store
db=Store()
db.init()
db.seed(Path(__file__).resolve().parent/"examples"/"verified_airway_summary.json")
print("Demo samples and verified public dataset summary seeded.")

