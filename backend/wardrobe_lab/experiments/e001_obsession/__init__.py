"""Experiment 001 — Can you quantify an obsession? (EXPERIMENTS.md)."""

from wardrobe_lab.experiments import ExperimentDef, register
from wardrobe_lab.experiments.e001_obsession import compute as findings

E001 = register(
    ExperimentDef(
        id="e001",
        number="001",
        title="Can you quantify an obsession?",
        question=(
            "How concentrated, repetitive and distinctive is the owner's animal-print "
            "collection, measured from photographs?"
        ),
        version=findings.VERSION,
        required_analyzers=(
            "segmentation.grabcut",
            "colour.kmeans_lab",
            "print.structure",
            "texture.glcm_fft",
        ),
        collect=findings.collect,
        compute=findings.compute,
    )
)
