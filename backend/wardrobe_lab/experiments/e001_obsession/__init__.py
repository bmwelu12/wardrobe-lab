"""Experiment 001 — Can you quantify an obsession? (EXPERIMENTS.md)."""

from wardrobe_lab.experiments import ExperimentDef, register

E001 = register(
    ExperimentDef(
        id="e001",
        number="001",
        title="Can you quantify an obsession?",
        question=(
            "How concentrated, repetitive and distinctive is the owner's animal-print "
            "collection, measured from photographs?"
        ),
    )
)
