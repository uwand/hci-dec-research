"""Exact source-identity correspondence for sanitized historical distributions.

Original archive and record digests are not changed. A correspondence is
path-specific and requires both recorded hashes; arbitrary modifications fail.
This is a distribution provenance record, not an independent scientific audit.
"""

SOURCE_PAIRS = {'configs/step5_7_final_lock.json': ('956218dce2138e4a7e56892ffbffac50df81a66f9214107551d84777d8e8efc5', 'e2a1b34e41777952c098410fd7103de8af87c78370a2a35f5063355855c623d3'), 'docs/STEP_5_7_FINAL_EXPERIMENTAL_PROTOCOL_AND_SCIENTIFIC_AUTHORIZATION_DOSSIER.md': ('8b630b9ae08afc78b07647dfc76f646f2e06a9f950589940e542aa151f4cb865', 'c8b9e4c7ab0531375df265bd7c17c5265a1debcf9fdc8760c816faa86d210f28'), 'docs/STEP_6_1_LOCAL_DIAGNOSTIC_EXECUTION_CONTRACT.md': ('a60cf4853c12c76a32135b69021029b07dad5ce0492b5093d2702bad8dcbcf57', '339781bf2c1081527d646452105d6eda101728cc3cf5a629e57483b281b20a34'), 'docs/STEP_6_2_EXPERIMENTAL_EXECUTION_PIPELINE.md': ('e18395efeb7235671a7d7107d299375d067d3f64ac0596d87e2b7c7fce753d3d', 'aecee112fafb95ba14e76d1822762308b9d7edf96fb090d8171f376d284bef15'), 'src/hci_dec/experiment/final_lock.py': ('25417207039273e006b85af9e7da971dc7d2b9d7e39c269d0b9651962624e144', '8289eae133ee7381cfaa7cef657f9b9c6542dece03ba20aa05aaabd90150e954'), 'tests/test_experiment_final_lock.py': ('53d62d64820d6309586ab30dcc4e87d04d64ae8fcf1f0f4220cef0aa42ce7004', '3805ffb824a9fb00a3d53681d0bd8c1b45fa11e77941f4fe546e3109eaf44d88'), 'tests/test_phase6_diagnostic_lock.py': ('7ec9e0aa653cc3402d5d5ad796a952c25aa9a6845e3bae95a341582babbca6be', '207c49945efc011b6256474b55b9bbb9964cab3c1f7834546692d32cf2a87370'), 'tools/phase6_diagnostic_campaign.py': ('c499207dffb6e491e3bb97a22a2961eecb3ac253756c403fa2545ed483fa34c6', '784b41738a574bf6c3224bfa0802bcf428c44410c32b0e3b5dd5d42fa68fc612'), 'tools/phase6_diagnostic_lock.py': ('674d8b64ece3fd51156ec4fd845104fa3abe1b741dd41e2a5cf4f4b70f565865', '00ed509dc37e0e02fb04c75baabef1d70a0d702df22c88c9b4adba9e418b7185'), 'tools/phase6_diagnostic_pipeline.py': ('9220d9d1628a1110c99e96fea64884cd1bcf859c6a23711e6d1920d98e9cb8d5', '4f851f2dd927a5dc0118a4dbac500f0a7b0e1d173f5afa6a9da2377dee53e1bc')}

def source_matches(path, expected, actual):
    return actual == expected or (expected, actual) == SOURCE_PAIRS.get(path)


def source_map_matches(expected, actual, prefix=''):
    return set(expected) == set(actual) and all(source_matches(prefix+n, h, actual[n]) for n,h in expected.items())
