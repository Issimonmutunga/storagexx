# storagexx: Technical Research Blueprint

Research Programme 01 · Electromagnetic Emergent Computing

**Central ambition:** Discover whether electromagnetic fields can form an emergent, programmable computational system in which useful computation arises from interactions between physical states rather than from explicitly sequenced digital instructions.

We will pursue two objectives simultaneously:

1. **Scientific:** Investigate new computational principles, including possibilities beyond conventional Turing-machine computation.
2. **Commercial:** Build storagexx Studio, a software research laboratory that can eventually become a platform for designing and testing unconventional computing architectures.

One important distinction: radical computation is our research ambition, not an established physical capability. We will distinguish mathematical possibility, numerical simulation and experimentally demonstrated physics throughout the project.

---

## 1. Research identity

| Attribute              | Decision                                                       |
| ---------------------- | -------------------------------------------------------------- |
| Physical medium        | Electromagnetic fields                                         |
| Information encoding   | Unrestricted; no predetermined encoding                        |
| Architecture           | Emergent and self-organising                                   |
| Computational ambition | Universal computation and investigation of more radical models |
| Initial product        | Software simulation and research platform                      |
| Long-term product      | Physical computing architecture                                |

### Foundational hypothesis

Conventional computing starts with predefined computational operations.

storagexx starts with a physical system.

We investigate whether a network of interacting electromagnetic states can develop computational capabilities through its own dynamics.

Our initial mathematical abstraction is:

$$
\frac{\partial \Psi}{\partial t} = \mathcal{F}(\Psi,\nabla\Psi,\rho,\theta)
$$

Where:

- $\Psi$ represents the electromagnetic state.
- $\nabla\Psi$ represents spatial variation.
- $\rho$ represents material or environmental properties.
- $\theta$ represents controllable physical parameters.
- $\mathcal{F}$ describes the evolution of the system.

This is a general research abstraction, not yet a specific physical law. The actual equations must be derived from Maxwell's equations and the constitutive properties of the medium.

---

## 2. Scientific foundations and research positioning

Our research should be physics-first: understand the capabilities of electromagnetic systems, then develop a theory of computation around those capabilities.

A particularly relevant publication is:

**Jaeger, Noheda & van der Wiel (2023): Toward a formal theory for computing machines made out of whatever physics offers.** [Nature Communications](https://www.nature.com/articles/s41467-023-40533-1)

The authors argue for a formal framework for designing unconventional computers from physical substrates, rather than forcing every substrate into traditional computational models.

Another important reference is the 2024 review **A Photonics Perspective on Computing with Physical Substrates** ([ScienceDirect](https://www.sciencedirect.com/science/article/pii/S2405428324000030)). It identifies the relationship between physical dynamics, information encoding, controllability and computation, and describes a physical computer as having three essential parts:

1. An interface that encodes inputs.
2. A physical substrate that transforms information.
3. A measurement system that extracts results.

This gives storagexx a useful foundation.

### Existing research we must build upon

- **Nonlinear optical reservoir computing** — Sunada & Uchida, 2019, *Scientific Reports*. Nonlinear wave dynamics provide high-dimensional representations and process temporal information. [Link](https://www.nature.com/articles/s41598-019-55247-y)
- **Optical next-generation reservoir computing** — 2025, *Light: Science & Applications*. Computation through light scattering in disordered media, including prediction of complex dynamical systems. [Link](https://www.nature.com/articles/s41377-025-01927-6)
- **Photonic computation of differential equations** — Ye et al., 2024, *Nanophotonics*. Programmable photonic circuit for solving PDEs, reporting 90% accuracy relative to a commercial solver. [Link](https://www.onlinelibrary.wiley.com/doi/abs/10.1515/nanoph-2023-0732)
- **High-throughput silicon photonic reservoir computing** — Wang et al., 2024, *Nature Communications*. Ultrafast silicon photonic reservoir engine reporting over 200 TOPS. [Link](https://www.nature.com/articles/s41467-024-55172-3)

### What should be different about storagexx?

- **Representation discovery:** Do not restrict the system to predefined amplitude or phase encoding. Investigate which combinations of electromagnetic properties naturally support computation.
- **Emergent architecture discovery:** Rather than manually constructing every computational connection, investigate how interaction rules generate useful computational structures.
- **Computational theory from physics:** Develop formal tests for what the resulting physical system can compute, including its limitations.

We cannot claim these ideas are unprecedented. Their combination into a systematic architecture-discovery platform is our proposed research contribution.

---

## 3. The physical model

The starting point is Maxwell's equations:

$$\nabla\cdot\mathbf{D}=\rho_f \qquad \nabla\cdot\mathbf{B}=0$$

$$\nabla\times\mathbf{E} =-\frac{\partial\mathbf{B}}{\partial t} \qquad \nabla\times\mathbf{H} =\mathbf{J}_f+\frac{\partial\mathbf{D}}{\partial t}$$

The constitutive relationship:

$$\mathbf{D} = \epsilon_0\mathbf{E}+\mathbf{P}$$

where $\mathbf{P}$ is material polarisation. In a linear medium $\mathbf{P}=\epsilon_0\chi^{(1)}\mathbf{E}$; in a nonlinear medium:

$$\mathbf{P}=\epsilon_0 \left[ \chi^{(1)}\mathbf{E} +\chi^{(2)}\mathbf{E}^2 +\chi^{(3)}\mathbf{E}^3+\cdots \right]$$

Nonlinear material responses can create new frequencies, couple electromagnetic modes and change the evolution of the field itself. For example, a third-order nonlinear response can support four-wave mixing. This gives us a physical mechanism through which the system can generate new computational states.

**Research question:** Can we exploit these interactions to construct a self-organising computational substrate?

### Electromagnetic representations must remain unrestricted

| Physical property    | Research possibility                   |
| -------------------- | -------------------------------------- |
| Frequency            | Spectral encoding                      |
| Phase                | Relational information                 |
| Amplitude            | Magnitude encoding                     |
| Polarisation         | Additional state dimension             |
| Spatial distribution | Spatially distributed information      |
| Temporal evolution   | Time-dependent computation             |
| Interference         | State combination                      |
| Resonance            | Selective response and possible memory |
| Nonlinear coupling   | State transformation                   |

Frequency is a property of an oscillatory signal, not an independent storage location. Different encoding schemes must be assessed for distinguishability, stability and decoding cost.

---

## 4. Proposed architecture: Emergent Electromagnetic Computational Substrate

Five interacting layers:

1. **Input and excitation** — External signals introduce information into the electromagnetic system.
2. **Field representation** — Information is distributed across frequency, phase, amplitude, polarisation, space and time.
3. **Emergent interaction network** — Modes interact through propagation, interference, coupling and nonlinear responses.
4. **Dynamic state and memory** — Attractors, persistent modes, feedback and state-dependent responses.
5. **Readout and interpretation** — Measurements extract results and determine whether a useful computation has occurred.

The novel architectural question is whether layers 3 and 4 can develop computational organisation from relatively simple interaction rules. We investigate both fixed and adaptive systems, with self-organisation as the primary direction.

### A radical possibility: computation without fixed nodes

What if computational units are not permanently defined? Electromagnetic modes could form temporary relationships through resonance and nonlinear coupling, making the computational network a dynamic phenomenon rather than a fixed circuit. We could investigate:

- Temporary computational clusters.
- Dynamically formed resonant pathways.
- Information distributed across collective states.
- Self-organising coupling patterns.
- Transitions between computational regimes.

This is a hypothesis worth testing, not an established property of electromagnetic networks.

---

## 5. Software architecture: storagexx Studio

The software is both our first commercial product and our scientific instrument. Its most important function is helping researchers discover computational behaviour they did not explicitly program.

### Components

| Component              | Responsibility                                                   |
| ---------------------- | ---------------------------------------------------------------- |
| Field Engine           | Simulate electromagnetic field evolution                         |
| Material Engine        | Model linear and nonlinear material responses                    |
| Interaction Engine     | Simulate coupling, interference and resonance                    |
| Encoding Laboratory    | Discover and compare information representations                 |
| Emergence Engine       | Explore self-organising configurations                           |
| Memory Laboratory      | Test persistent states and retrieval                             |
| Computation Laboratory | Test mathematical and computational tasks                        |
| Discovery Engine       | Identify unexpected computational capabilities                   |
| Benchmark Engine       | Compare accuracy, energy estimates and computational performance |

### Technology stack

| Layer                        | Technology         |
| ---------------------------- | ------------------ |
| Core numerical engine        | Python             |
| Numerical arrays             | NumPy              |
| Differential equations       | SciPy              |
| Signal processing            | SciPy FFT          |
| Electromagnetic simulation   | Meep               |
| High-performance computation | JAX or PyTorch     |
| API                          | FastAPI            |
| Frontend                     | React + TypeScript |
| Visualisation                | Plotly + Three.js  |
| Experiment storage           | PostgreSQL         |
| Initial local storage        | SQLite             |

[Meep](https://meep.readthedocs.io/en/latest/) is an open-source FDTD electromagnetic simulation package, letting us investigate actual field evolution rather than abstract sine-wave models. Also evaluate [COMSOL Wave Optics](https://www.comsol.com/wave-optics-module) for reference modelling, [JAX](https://jax.readthedocs.io/) for differentiable modelling and [SciPy](https://www.scipy.org/) for numerical experiments.

### Key architectural decision

Separate the **physics engine** (*what happens when these states interact?*) from the **interpretation engine** (*can the resulting behaviour perform a useful computation?*). Otherwise we risk programming the desired answer into the simulation and mistaking it for emergent computation.

---

## 6. Computational Discovery Lab

Its purpose is to search for computational behaviour that emerges from physical dynamics.

1. Generate a population of electromagnetic network configurations.
2. Assign different coupling strengths, material properties and initial conditions.
3. Simulate their evolution.
4. Extract observable properties of the resulting states.
5. Test those states against mathematical tasks.
6. Measure computational performance.
7. Identify configurations with interesting behaviour.
8. Modify and explore promising configurations.

Search techniques: evolutionary algorithms, Bayesian optimisation, genetic programming, differentiable simulation, information-theoretic analysis, reinforcement learning.

The optimiser must not silently become the computational mechanism. If a genetic algorithm finds a network that multiplies, we must establish whether the multiplication is performed by the electromagnetic dynamics or by the external search and decoding software.

**Flagship experiment:** give the engine a task (inputs: two numbers; target: their product) without specifying the architecture, let it search over field representations, nonlinear responses, coupling configurations and readout functions, then test whether the physical system develops a reusable multiplication mechanism.

---

## 7. The fundamental experiments

| # | Experiment | Output |
|---|---|---|
| 01 | **Emergent information representation** — represent numbers without one-to-one frequency assignments (frequency combinations, phase, polarisation, spatial modes, temporal patterns). | Comparison of schemes by capacity, distinguishability, robustness, decoding complexity. |
| 02 | **Natural computational operations** — addition, multiplication, correlation, integration, nonlinear transforms. | Demonstrated primitives with error measurements. |
| 03 | **Emergent computational organisation** — simple interaction rules producing useful structure. | Networks with repeatable behaviour without specifying every connection. |
| 04 | **Distributed memory** — persistence, retrieval, disturbance resistance, partial failure, interference between stored states. | A measured model of distributed physical memory. |
| 05 | **Self-organising computation** — feedback so dynamics adapt to inputs and prior states. | A reconfigurable physical computational architecture. |
| 06 | **Computational universality** — programmable transitions, composition, conditional behaviour, reliable state preservation. | A formal universality argument under stated physical and numerical assumptions. |

---

## 8. Beyond Turing computation

**Question A: Can electromagnetic systems implement universal computation?** A realistic objective; continuous dynamical systems can be Turing-universal under suitable conditions.

**Question B: Can they compute something no Turing machine can (hypercomputation)?** Theoretical models include infinite-precision real computation, Zeno machines, relativistic spacetime constructions and dynamical systems with encoded noncomputable information. No established experimental electromagnetic computer performs hypercomputation. Any claimed extra power must survive finite bandwidth, energy, noise, precision and measurement constraints. See [Physical Constraints on Hypercomputation (2008)](https://www.sciencedirect.com/science/article/pii/S0304397507008778).

| Level   | Objective                                          |
| ------- | -------------------------------------------------- |
| Level 1 | Conventional numerical and signal-processing tasks |
| Level 2 | Universal programmable computation                 |
| Level 3 | Investigate models beyond Turing computation       |

Level 3 stays theoretical until a physically meaningful mechanism is identified. An infinite-precision mathematical variable is not automatically an infinite-capacity physical memory.

---

## 9. MVP specification

**storagexx Studio 0.1 — Electromagnetic Computation Laboratory**

### Screens

| Screen            | What it does                                   |
| ----------------- | ---------------------------------------------- |
| Workspace         | Create and manage experiments                  |
| Field Designer    | Define electromagnetic configurations          |
| Material Designer | Define material and nonlinear properties       |
| Network Designer  | Create interacting regions and coupling        |
| Simulation        | Observe field evolution                        |
| Spectrum Analysis | Analyse frequency components                   |
| State Explorer    | Inspect emergent states and attractors         |
| Computation Bench | Run mathematical tests                         |
| Discovery Lab     | Search for useful computational configurations |
| Results           | Compare and export experiments                 |

### First release boundaries

Do not attempt to simulate an entire physical computer. Support:

- Two-dimensional electromagnetic simulations.
- Small networks of coupled modes.
- Linear and selected nonlinear interactions.
- Frequency and phase analysis.
- Noise and perturbation testing.
- Simple numerical computation benchmarks.

Full 3D Maxwell simulations, complex material physics and hardware emulation come later.

### storagexx Experiment 001 — Emergent multiplication through electromagnetic interaction

**Objective:** Determine whether a nonlinear electromagnetic interaction can encode, transform and recover the product of two numerical inputs.

**Procedure:**
1. Encode two inputs into field configurations.
2. Introduce nonlinear coupling.
3. Simulate field evolution.
4. Extract generated frequency components.
5. Decode the result.
6. Compare with ordinary numerical multiplication.
7. Repeat under varying noise and precision.

**Measurements:** numerical error, SNR, latency, encoding/decoding overhead, stability, energy estimate, parameter sensitivity.

**Success criterion:** A repeatable multiplication mechanism with a defined operating range and an independently verified decoding process.

Frequency mixing does not automatically compute the product of encoded values; encoding, interaction and readout must jointly implement the mapping. This experiment establishes whether that mapping can be achieved.

---

## 10. Methodology and validation

Every experiment has four independent stages:

- **A. Mathematical specification** — define the expected behaviour.
- **B. Physical simulation** — implement and simulate the equations.
- **C. Computational verification** — independently decode and compare.
- **D. Physical feasibility** — estimate survival under realistic noise, material limits, finite precision and measurement cost.

### Benchmarks

| Metric          | What it tells us                                              |
| --------------- | ------------------------------------------------------------- |
| Accuracy        | How close is the result to the expected answer?               |
| Precision       | How many reliable numerical distinctions can be represented?  |
| Latency         | How long does the physical computation take?                  |
| Energy          | Total energy cost, including control and readout              |
| Bandwidth       | How much information can be processed?                        |
| Robustness      | Response to disturbances                                      |
| Scalability     | Behaviour as the number of interacting states increases       |
| Programmability | Can the same system perform different tasks?                  |
| Memory          | Can information persist and be retrieved?                     |

Compare complete systems — including encoding, control, readout and calibration — not just the physical interaction against a whole digital computer.

---

## 11. Roadmap (first six months)

| Month | Focus | Deliverable |
|---|---|---|
| 1 | Maxwell equations, nonlinear optics, coupled-mode theory, continuous computation & universality, review of photonic architectures | Research specification |
| 2 | Field representations, superposition/interference, coupled oscillators, frequency/phase analysis, reproducible experiments | storagexx physics engine |
| 3 | Nonlinear interaction models, numerical operation experiments, noise/error analysis, independent verification | First computational demonstrations |
| 4 | Dynamic network formation, feedback, state transitions, attractor/resonance analysis | Emergence laboratory |
| 5 | Automated architecture exploration, experiment management, UI, benchmarking dashboard | storagexx Studio alpha |
| 6 | Reproduce experiments, compare to established methods, documentation, researcher evaluations, identify hardware experiments | Public research MVP |

These are development targets, not guaranteed research outcomes.

---

## 12. Commercial strategy

| Product | Description | Customers | Revenue |
|---|---|---|---|
| **storagexx Studio** | Research and simulation platform | Universities, engineering researchers, physics labs, unconventional computing teams | Individual subscriptions, institutional & enterprise licences, premium simulation |
| **storagexx Discovery** | Automated discovery of computational configurations | Semiconductor researchers, photonics companies, AI labs | Research licences, API access, enterprise deployments |
| **storagexx Compute** | Eventual physical electromagnetic accelerator | Scientific computing, signal processing, specialised AI | Hardware, integration, IP licensing |

**Positioning:** not a GPU/CPU replacement, but *a platform for designing and discovering computational systems that exploit physical dynamics.*

---

## 13. IP and novelty strategy

The broad concept of electromagnetic computation has extensive prior art. Potentially protectable contributions:

- A new information representation.
- A novel self-organising computational architecture.
- A new method of discovering computational structures.
- A specific nonlinear interaction mechanism.
- A new approach to distributed electromagnetic memory.
- A reproducible implementation with demonstrated performance advantages.

Maintain a research notebook: hypothesis, mathematical model, experiment configuration, results, prior-art references, reproducibility info, novel contribution, failed approaches. Obtain an IP assessment before public disclosure.

---

## 14. Research risks

| Risk                                                    | Response                                                        |
| ------------------------------------------------------- | --------------------------------------------------------------- |
| Existing research already covers the proposed mechanism | Systematic prior-art mapping                                    |
| Simulation appears computationally powerful but is not  | Separate physical dynamics from digital control                 |
| Nonlinear interactions are difficult to control         | Explore several electromagnetic regimes                         |
| Memory is unstable                                      | Investigate attractors, feedback and persistent material states |
| Noise destroys precision                                | Error analysis and redundancy                                   |
| Architecture is not universal                           | Establish its actual computational class                        |
| No performance advantage emerges                        | Find specialised applications or revise the architecture        |

A simulation that needs a GPU to reproduce a wave interaction does not establish that a physical implementation will be efficient; it only helps investigate the dynamics.

---

## 15. Research library

**Foundational theory**
1. [Toward a formal theory for computing machines made out of whatever physics offers (2023)](https://www.nature.com/articles/s41467-023-40533-1)
2. [Physical constraints on hypercomputation (2008)](https://www.sciencedirect.com/science/article/pii/S0304397507008778)

**Electromagnetic computing**
3. [A photonics perspective on computing with physical substrates (2024)](https://www.sciencedirect.com/science/article/pii/S2405428324000030)
4. [Reconfigurable application-specific photonic integrated circuit for solving PDEs (2024)](https://www.onlinelibrary.wiley.com/doi/abs/10.1515/nanoph-2023-0732)

**Emergent and nonlinear computation**
5. [Photonic reservoir computing based on nonlinear wave dynamics at microscale (2019)](https://www.nature.com/articles/s41598-019-55247-y)
6. [Optical next generation reservoir computing (2025)](https://www.nature.com/articles/s41377-025-01927-6)

**Performance and scaling**
7. [Ultrafast silicon photonic reservoir computing engine delivering over 200 TOPS (2024)](https://www.nature.com/articles/s41467-024-55172-3)
8. [Photonic reservoir computing: a thematic review (2026)](https://iopscience.iop.org/article/10.1088/2515-7647/ae2e67)

---

## 16. What storagexx should ultimately become

**Don't build a simulator that merely reproduces known electromagnetic behaviour. Build a platform that searches for computational behaviour in electromagnetic systems.**

A researcher could ask: Can this system remember? Multiply? Optimise? Recognise patterns? Reorganise itself for a new task? What is its maximum computational capability? What behaviours emerge as parameters change?

Eventually we could build a library of discovered physical computational primitives and assemble them into new architectures.

---

## storagexx 0.1 — Project Charter

- **Objective:** Develop a software platform for investigating emergent computation in electromagnetic systems.
- **Primary research hypothesis:** Electromagnetic systems with suitable nonlinear interactions, feedback and state dynamics may provide reusable computational capabilities that can be discovered and characterised.
- **Initial technical demonstration:** A simulated electromagnetic network that performs a verified mathematical transformation through its physical dynamics.
- **Primary research contribution:** A systematic methodology for discovering, evaluating and classifying computational capabilities emerging from electromagnetic interactions.
- **Commercial deliverable:** storagexx Studio, a usable research and simulation platform.
- **Long-term ambition:** A programmable, self-organising electromagnetic computer, with universality and any capabilities beyond conventional computation investigated rigorously.

> Our first major discovery should not necessarily be a faster multiplication operation. It should be a new computational principle that we can explain mathematically, reproduce in simulation and eventually demonstrate physically.
