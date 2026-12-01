# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Rahul Sathe
"""JyotishNet model pipeline (phase 2 onwards): synthetic data, graph features, training.

Everything here sits on top of the Layer 0 engine (`jyotishnet_engine`) and never
changes it: the engine computes, this package records what it computed and turns it
into tensors for the network.
"""
