
import sys
import numpy as np
import pandas as pd
import scipy
import sklearn
import networkx as nx
import matplotlib
import pytest
import yaml

print("=== HCI-DEC Research Environment ===")

print("Python:", sys.version.split()[0])
print("NumPy:", np.__version__)
print("pandas:", pd.__version__)
print("SciPy:", scipy.__version__)
print("scikit-learn:", sklearn.__version__)
print("NetworkX:", nx.__version__)
print("Matplotlib:", matplotlib.__version__)
print("pytest:", pytest.__version__)
print("PyYAML:", yaml.__version__)

# Simple numerical verification
votes = np.array([120, 85, 95])
total_votes = np.sum(votes)

assert total_votes == 300

print("Total simulated votes:", total_votes)
print("HCI-DEC environment: OK")
