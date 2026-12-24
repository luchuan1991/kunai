---
name: molecular-docking
description: "AutoDock Vina and Vinardo docking through Meeko: box from a reference ligand or pocket residues, receptor and ligand PDBQT prep, protonation, seeds and exhaustiveness, box-edge and score-gap flags, ligand efficiency, redocking validation, virtual screening. Strategy: structure-based-drug-design."
license: MIT
allowed-tools: Read Write Edit Bash
compatibility: "Cloud host only: needs the vina binary and Meeko (mk_prepare_ligand.py, mk_prepare_receptor.py) on PATH, both in the ClawsGO cloud environment. The bundled scripts use only the Python standard library. CPU only; no GPU or API key required."
metadata:
  version: "1.0"
  skill-author: K-Dense Inc.
---

# AutoDock Vina

Local tasks don't have Vina or Meeko; run this skill on a cloud host (see Tools in the ClawsGO
cloud environment below).

Classical, CPU-only, physics-style docking: put a ligand in a defined box and search for the pose
that minimises an empirical scoring function. Unlike diffusion pose generators such as DiffDock, it
returns a score you can rank with; unlike cofolding models such as Boltz, it needs a receptor
structure and a defined site, and runs on an ordinary CPU. Strategy (is the target druggable, which
docking mode fits, when to escalate to MD or FEP) belongs to structure-based-drug-design; this skill
runs the docking.

**Docs:** [autodock-vina.readthedocs.io](https://autodock-vina.readthedocs.io) ·
[meeko.readthedocs.io](https://meeko.readthedocs.io)
**Checked against:** Vina 1.2.7, Meeko 0.7.1 (the ClawsGO cloud environment has Meeko 0.8.0).

Read [references/receptor-preparation.md](references/receptor-preparation.md) and
[references/ligand-preparation.md](references/ligand-preparation.md) before running anything —
that is where accuracy is won. Read
[references/scoring-and-interpretation.md](references/scoring-and-interpretation.md) before
reporting a number, and [references/troubleshooting.md](references/troubleshooting.md) when
something fails.

**Tools in the ClawsGO cloud environment.** `vina` (AutoDock Vina 1.2 CLI; the Python bindings run with `conda-run docking python`),
`smina`, `obabel`, `autogrid4`, meeko (`mk_prepare_receptor.py`, `mk_prepare_ligand.py`, `mk_export.py`),
`pdb2pqr`, and `propka3` are installed. ADFR's `prepare_receptor`, `reduce`, and Molscrub's `scrub.py`
are not: prepare receptors with `mk_prepare_receptor.py --read_pdb` (its `-i` reader needs ProDy, which
is not installed), and build ligands with `obabel -p <pH>` plus the RDKit route in
[references/ligand-preparation.md](references/ligand-preparation.md); `obabel -p` is for ligands only.
Add receptor hydrogens with the pdb2pqr/PROPKA route below or the PDBFixer step in
[references/receptor-preparation.md](references/receptor-preparation.md): meeko rejects a receptor
protonated by Open Babel (`--read_pdb` reports every residue as interrupted). For PROPKA
protonation states, the preinstalled `propka3` and `pdb2pqr` commands currently fail when they reach
PROPKA, so install both into their own environment once (pdb2pqr pins docutils<0.18, which would shadow the
system docutils that Sphinx needs): `python3 -m venv --system-site-packages ~/.venvs/pdb2pqr &&
~/.venvs/pdb2pqr/bin/python -m pip install propka==3.5.1 pdb2pqr==3.7.1`, then run
`~/.venvs/pdb2pqr/bin/python -m pdb2pqr --ff AMBER --keep-chain --titration-state-method propka
--with-ph <pH> --pdb-output receptor_H.pdb receptor.pdb receptor.pqr`, then prepare `receptor_H.pdb`
with `mk_prepare_receptor.py --read_pdb` (meeko's `--read_pqr` cannot parse pdb2pqr's PQR: it reads the
charge column as the residue number without chain IDs, and insertion codes such as `184A` with them).
fpocket is not preinstalled either; install it once with `micromamba create -y -n fpocket -c conda-forge
-c bioconda fpocket && micromamba clean -a -y` (the clean drops about 1 GB of download cache) and run
`micromamba run -n fpocket fpocket -f receptor.pdb` (results go to `receptor_out/` next to the input).
P2Rank and SiteMap are not available.

## Before anything else: what the score is

Vina's "affinity" in kcal/mol is an empirical scoring function with roughly **2–3 kcal/mol
error** — about two orders of magnitude in Kd. It is useful for enriching a library and for
predicting a pose. It is not a predicted binding free energy, it is not comparable across targets
or across scoring functions, and a −9.5 and a −8.2 are not distinguishable. Report it as what it
is.

It also **scales with heavy-atom count**, so a library ranked by raw score puts the biggest
molecules on top. Rank with ligand efficiency alongside; the parser computes it.

## The workflow

```bash
# 1. box, from the co-crystal ligand of a holo structure
python3 D:/kunai/kunai/skills/molecular-docking/scripts/make_box.py 1iep.cif \
    --reference-ligand STI --out box.txt --box-pdb box.pdb

# 2. receptor and ligand PDBQT (Meeko, external)
mk_prepare_receptor.py --read_pdb receptor_H.pdb -o receptor -p -v \
    --box_center 15.190 53.903 16.917 --box_size 20 20 20
obabel ligands.smi -O ligands_ph.smi -p 7.4
# then 3D with RDKit (references/ligand-preparation.md) -> ligands_3d.sdf, one file for the library

# 3. dock (a multi-molecule SDF is split and every molecule is prepared and docked)
python3 D:/kunai/kunai/skills/molecular-docking/scripts/dock_batch.py run \
    --receptor receptor.pdbqt --config box.txt --ligands ligands_3d.sdf \
    --exhaustiveness 32 --seed 42 --workers 2 --out-dir docking/

# 4. read the results, with the sanity checks
python3 D:/kunai/kunai/skills/molecular-docking/scripts/parse_vina_output.py docking/*_out.pdbqt \
    --config box.txt --summary
```

`dock_batch.py check` verifies the toolchain first; `--dry-run` prints every command without
running it.

## The box is the parameter that matters

Too small and the correct pose cannot fit. Too large and the search dilutes — the exhaustiveness
budget is fixed, so doubling the volume halves the sampling density and quietly degrades every
result.

```bash
# see what is bound before choosing
python3 D:/kunai/kunai/skills/molecular-docking/scripts/make_box.py 1iep.cif --list-ligands
# component  chain  resseq  atoms
# STI        A      201     37

python3 D:/kunai/kunai/skills/molecular-docking/scripts/make_box.py 1iep.cif --reference-ligand STI
# center_x = 15.190   size_x = 18.664
# center_y = 53.903   size_y = 26.739
# center_z = 16.917   size_z = 23.526
```

Four ways to define it, in descending order of reliability: `--reference-ligand` (a bound ligand
in a holo structure), `--residues A:790,A:797,A:855` (known pocket residues), `--center/--size`
(explicit), and `--chain` (blind docking, which rarely reproduces a known pose — the script warns).
`--padding` adds 5 Å on every side of the selection by default; 5–8 Å per side (10–16 Å per axis)
is the usual range, and the one structure-based-drug-design uses.

Ligand auto-selection skips waters, ions, buffers, and cryoprotectants, so the box does not land
on a sulfate. Write `--box-pdb` and load it next to the receptor in PyMOL; looking at the box
takes ten seconds and catches the coordinate mix-ups that produce a whole campaign of nonsense.

## Reading results, including the failure flags

```bash
python3 D:/kunai/kunai/skills/molecular-docking/scripts/parse_vina_output.py out.pdbqt --config box.txt
```

```
ligand  rank  affinity_kcal_mol  ligandEfficiency  heavyAtoms  rmsd_lb  atEdge
lig1    1     -12.5              -0.34             37          0.000
lig1    2     -12.2              -0.33             37          1.234    +x
lig1    3     -9.1               -0.25             37          3.456

# warning: lower-ranked pose(s) within 1 A of the box wall (+x); the best pose is clear
# warning: best and second pose differ by only 0.30 kcal/mol
```

- **`atEdge` on the best pose invalidates its score.** A best pose touching the wall means the
  optimum may lie outside the box. Enlarge or recentre and re-dock. A lower-ranked pose at the wall
  is reported as a note, not a failure. Passing `--config` is what enables this check, and it is
  the reason to pass it.
- **A sub-0.5 kcal/mol gap** between the top two poses means the ranking is not a discrimination.
- `rmsd_lb`/`rmsd_ub` are measured from the best pose, so a large spread means several distinct
  binding modes and a small one means the search kept converging — that is a good sign.

## Settings that are not the defaults

- **`--exhaustiveness 32`, not 8.** For the imatinib tutorial the AutoDock Vina documentation notes
  that the default of 8 occasionally misses the correct pose and that 32 gives a more consistent
  result. The default was tuned for small rigid ligands in a tight box.
- **`--seed`.** The search is stochastic; without a fixed seed the run is not reproducible, and a
  ranking that changes between seeds is not a ranking.
- **`--scoring vinardo`** is worth trying when Vina's poses look wrong. Scores from different
  functions are *not comparable with each other*.

## Validate before you trust

Redock the co-crystal ligand into its own structure and measure RMSD to the crystal pose in place, without
re-superposing (RDKit `rdMolAlign.CalcRMS`; `GetBestRMS` aligns first and hides a misplaced pose). Under
2 Å means the box, the protonation, and the receptor preparation can reproduce a known answer.
Above that, fix the setup before docking anything unknown. Then cross-dock ligands from other
structures of the same target — that predicts screening performance far better than self-docking.

One run, one hour, and it is the only calibration the method offers.

## Where this fails

Metalloenzymes, highly charged pockets, water-mediated binding, induced fit needing backbone
movement, covalent inhibitors, ligands with more than ~15 rotatable bonds, and fragments. In
those cases say the method does not apply rather than reporting a score anyway.
[references/troubleshooting.md](references/troubleshooting.md) covers each and names the
alternatives (smina, gnina, AutoDock-GPU, covalent protocols).

## Composing with other skills

- pdb-database → before: find and download the structure, and check that the site residues are
  actually resolved.
- structure-based-drug-design → before and after: is the pocket worth docking into at all, which
  docking mode fits, and when a result needs MD or free-energy methods instead of a score.
- Before docking, triage and standardise the library (PAINS and other alerts, salts, duplicates);
  docking 20,000 PAINS wastes the compute and pollutes the hit list.
- gromacs-workflow → after: run the top poses; a pose that leaves the site in 10 ns was not a
  pose.
- chembl-database → validation: known actives against your target, for decoy enrichment.

## 示例

在对话里直接说明目标即可调用，例如：

> 用「AutoDock Vina」AutoDock Vina and Vinardo docking through Meek…。

带脚本时按上文命令执行（参数以「使用步骤」为准）。
