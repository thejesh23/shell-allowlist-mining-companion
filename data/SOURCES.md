# Data sources

Raw files are not redistributed here. Download them at these revisions and check the hashes.

- SWE-agent runs, CC BY 4.0: https://huggingface.co/datasets/nebius/SWE-agent-trajectories, revision 68195a1450865274106246d0d0296a1d6807b88e, files data/train-000NN-of-00012.parquet saved as sweagent/NN.parquet
- OpenHands runs, CC BY 4.0: https://huggingface.co/datasets/nebius/SWE-rebench-openhands-trajectories, revision 35455389ab51bf5e2306bfd436ef72d0f98bf882, file trajectories.parquet saved as openhands/all.parquet
- GTFOBins: https://github.com/GTFOBins/GTFOBins.github.io, commit acd524623f9c406acedd2754ebd9c2431f3675ad, folder _gtfobins saved as gtfo/_gtfobins
- Shipped lists: sources and commits in the header of allowmine/lists.py

```
5a395e8c7bb8ddc4b8f4d268506b3a0e2cf9b5ec3922600117322fe788067a13  sweagent/00.parquet
fca106cce0f09891c2fadc032fb304da9ae5a7c31d2a39eb7ec70a7bdd4a9882  sweagent/01.parquet
fc28c2ab014c6c90d72026dda9cf8753e37b4b7b128c05c4232980cdcc99f3f7  sweagent/02.parquet
b6a4e13118de1792b383c077bf6023881a9ff5d4c171a75e767ffb5ad7c037c5  sweagent/03.parquet
d1a8d8d3bafbfd589d32a42d4b0a321f107d9aab170e3dc2f749b0f252a958c5  sweagent/04.parquet
c507212cd721512240a1bb87a8554bb7b429a9c03649c1473eb3d9e4673e6aca  sweagent/05.parquet
fcad81ec5704cb2dc8502a70a1a6cd86a7032227d8de7a613d904636ee53337c  sweagent/06.parquet
65547ce464ae1bbff550eacfcfec251ee1cb9b439744389a66bb97a8d5aa1cdb  sweagent/07.parquet
bfbd9a58fc9494b49ebd73d5f5e6836a72ae557cbc7ee59d2b2e3f91e3d44027  sweagent/08.parquet
8b4c45d8811f0fbbbc5fc46157312ddccb010c439d9e18289ae3ca3e5387ff09  sweagent/09.parquet
419e02daa099343e73d45d298b64e574ee012398ebbe19e5798526e5f1336b12  sweagent/10.parquet
7c3ccb843bab5457e29a82d9a36a3d59b8e1778c1d97324643c5f85a0d3f9492  sweagent/11.parquet
14048dd1fcd22ce094b6e85f8a38f223a9ef1327031aaaad052804870212efa1  openhands/all.parquet
afe286956f27472819d18a5ad63938b6c66be911fbd1abb003dbd366f4c3b3b6  gtfo/gtfo.tgz
```

## Tools the frequency heuristics are modelled on

Read on 2026-12-27; described by their readme or skill text, not by all of their code. Each proposes allow rules by counting commands in session logs.
- Claude Code, bundled skill `fewer-permission-prompts`: https://code.claude.com/docs/en/commands
- https://github.com/ArjenSchwarz/agentic-coding (skill `permission-analyzer`)
- https://github.com/bigfnj/permission-wildcarding (default threshold: 3 successful runs)
- https://github.com/nrzz/claude-permission-doctor (groups by program and subcommand, default minimum: 3)
