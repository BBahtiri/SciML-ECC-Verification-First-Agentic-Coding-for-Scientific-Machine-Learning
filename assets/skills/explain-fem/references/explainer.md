# The Finite Element Method, Derived

This explainer follows the eight-part structure used by every SciML-ECC explainer. The running example is an elastic bar; the same steps carry over to two and three dimensions, with the gradient in place of d/dx and the divergence theorem in place of integration by parts.

## 1. Strong Form

$$
-\frac{d}{dx}\left(EA\,\frac{du}{dx}\right) = q \quad \text{on } (0, L), \qquad u(0) = 0, \qquad EA\,\frac{du}{dx}(L) = P
$$

| Symbol | Meaning                         | Unit | Validity                               |
| ------ | ------------------------------- | ---- | -------------------------------------- |
| `u`    | axial displacement              | m    | small displacements                    |
| `EA`   | axial stiffness, modulus × area | N    | linear elastic material, `EA > 0`      |
| `q`    | distributed axial load          | N/m  | integrable on (0, L)                   |
| `P`    | end force at `x = L`            | N    | point load on the boundary             |
| `N`    | axial force, `N = EA du/dx`     | N    | Hooke's law, strain much less than one |

The condition `u(0) = 0` is essential (it constrains the trial space); `EA u'(L) = P` is natural (it appears in the weak form by itself).

## 2. Derivation

Multiply by a test function `v` that vanishes where `u` is prescribed, `v(0) = 0`, and integrate:

$$
\int_0^L -\left(EA\,u'\right)' v \, dx = \int_0^L q\, v \, dx
$$

Integrate by parts. The boundary term keeps the natural condition:

$$
\int_0^L -\left(EA\,u'\right)' v \, dx = \int_0^L EA\,u'\,v' \, dx - \Big[EA\,u'\,v\Big]_0^L
$$

At `x = 0` the term vanishes because `v(0) = 0`; at `x = L` it equals `P v(L)`. The weak form is: find `u` with `u(0) = 0` such that

$$
\underbrace{\int_0^L EA\,u'\,v' \, dx}_{a(u, v)} = \underbrace{\int_0^L q\, v \, dx + P\, v(L)}_{\ell(v)} \qquad \text{for all } v \text{ with } v(0) = 0.
$$

Galerkin's method looks for `u_h` in a finite-dimensional space `V_h` and asks the same equation only for `v_h` in `V_h`. With linear shape functions on an element of length `h`, mapped by `x = x_1 + \xi h`:

$$
N_1 = 1 - \xi, \qquad N_2 = \xi, \qquad \frac{dN_i}{dx} = \frac{1}{h}\frac{dN_i}{d\xi}
$$

$$
K_e = \int_0^1 EA\, \frac{dN_i}{dx}\frac{dN_j}{dx}\, h \, d\xi = \frac{EA}{h}\begin{bmatrix} 1 & -1 \\ -1 & 1 \end{bmatrix}, \qquad f_e = \int_0^1 q\, N_i\, h\, d\xi = \frac{q h}{2}\begin{bmatrix} 1 \\ 1 \end{bmatrix}
$$

Quadratic elements give `K_e = EA/(3h) [[7, -8, 1], [-8, 16, -8], [1, -8, 7]]`.

## 3. Symbolic Check

`scripts/check_derivation.py` reproduces every step above with SymPy: the integration-by-parts identity for general polynomials, the strong and weak forms of the exact solution, the linear and quadratic element matrices, the consistent load, partition of unity, the rigid-body null space, and Galerkin orthogonality. It also confirms that dropping the boundary term or the Jacobian `1/h` breaks the result.

## 4. Algorithm

1. Mesh `[0, L]` into elements and number the nodes.
2. For each element, compute `K_e` and `f_e` and add them into the global `K` and `f` by node number.
3. Add the point load `P` to the entry of the node at `x = L`.
4. Impose `u(0) = 0` by eliminating that row and column, or by a penalty or Lagrange multiplier.
5. Solve `K u = f`. For the bar, `K` is symmetric, positive definite after step 4, and tridiagonal.
6. Recover strains `(u_{i+1} - u_i)/h`, forces `EA` times the strain, and the reaction at the fixed node from the eliminated row.

## 5. Assumptions and Limits

- Coercivity: `a(v, v) >= alpha |v|^2` needs `EA > 0` and enough essential conditions to remove rigid motion. Without `u(0) = 0`, `K` is singular.
- Céa's lemma: the Galerkin error is the best possible in the energy norm, up to the constant `sqrt(continuity / coercivity)`. Expect rate 1 in the energy norm and rate 2 in L2 for linear elements on smooth solutions.
- In one dimension, linear elements are exact at the nodes for this problem; that does not carry over to two and three dimensions.
- Locking: nearly incompressible materials and thin bending structures make low-order displacement elements far too stiff. Use mixed, reduced-integration or higher-order elements there.
- Reduced regularity (corners, cracks, point loads in 2D and 3D) lowers convergence rates; refine locally.

## 6. Worked Reference Case

`scripts/reference_case.py` solves the bar with `L = 2 m`, `EA = 2.1e7 N`, `q = 1000 N/m`, `P = 5000 N` on 4, 8, 16 and 32 elements. The exact tip displacement is `u(L) = (q L^2 / 2 + P L) / EA = 5.714e-4 m`. The script reports nodal exactness to round-off, energy-norm rate 1.00 and L2 rate 2.00, checks the five contracts of the axial-bar spec on the computed field, and catches a dropped end force and reversed element lengths.

## 7. Map to Code

Search the person's repository for where each term lives before explaining their code:

- the element integral (`K_e`, often a loop over quadrature points with `dN/dx` and `det J`);
- the scatter into the global matrix by node or degree-of-freedom numbering;
- the essential boundary condition (elimination, penalty or Dirichlet helper);
- the natural boundary term (a surface or point load assembled into `f`);
- the recovery of fluxes, stresses or reactions.

Quote the file and line for each before saying the code matches the math.

## 8. Common Mistakes

| Mistake                                  | Symptom                                        | Caught by                                                       |
| ---------------------------------------- | ---------------------------------------------- | --------------------------------------------------------------- |
| Boundary term dropped or with wrong sign | Wrong response to traction or end force        | `dropped-boundary-term` mutation, `global-equilibrium` contract |
| Missing Jacobian or `det J`              | Stiffness scales wrongly with element size     | `missing-jacobian` mutation, convergence rates                  |
| Wrong node order in an element           | Negative lengths or volumes, wrong sign of `u` | `reversed-element-lengths` mutation                             |
| End or surface load not assembled        | Reaction does not balance applied load         | `dropped-end-force` mutation                                    |
| No essential condition                   | Singular stiffness matrix                      | `rigid-body-null-space` check                                   |
| Under-integrated element                 | Spurious zero-energy modes                     | Eigenvalue count of `K_e`, `add-manufactured-solution-test`     |

## Three Depths

- **Intuition:** the weak form asks the equation to hold on average against every allowed test shape, and the element matrices are springs whose stiffness is `EA/h`.
- **Engineer:** sections 1 to 6 as written, with the reference case run and its numbers quoted.
- **Researcher:** Sobolev spaces `H^1_0`, the Lax-Milgram theorem for existence and uniqueness, Céa's lemma with the interpolation estimate for rates, and a posteriori error estimators for adaptive refinement.
