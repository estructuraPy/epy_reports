# Display math

## Roof rafter R-1: sawn timber 2x8, NDS 2018 LRFD

**Effective length (very high lu/d) (axis y)** (`tb.fx.le_vhigh.y`, formula)

$$
\begin{aligned}
k_{le} &= 1.84 \\
l_{u} &= 3\,\mathrm{m} \\
l_{e} &= k_{le} \cdot l_{u} = 1.84 \cdot 3\,\mathrm{m} = 5.52\,\mathrm{m}
\end{aligned}
$$

*Reference: 2018awca, table Table 3.3.3 and footnote 1, printed p. 16*

**Beam slenderness ratio RB (axis y)** (`tb.fx.rb.y`, formula)

$$
\begin{aligned}
l_{e} &= 5.52\,\mathrm{m} \\
d &= 0.18415\,\mathrm{m} \\
b &= 0.0381\,\mathrm{m} \\
R_{B} &= \sqrt{\frac{l_{e} \cdot d}{b^{2}}} = \sqrt{\frac{5.52\,\mathrm{m} \cdot 0.18415\,\mathrm{m}}{0.0381\,\mathrm{m}^{2}}} = 26.462
\end{aligned}
$$

*Reference: 2018awca, equation Eq. 3.3-5, printed p. 17*

**Critical beam buckling design value FbE (axis y)** (`tb.fx.fbe.y`, formula)

$$
\begin{aligned}
k_{E} &= 1.2 \\
E_{min}' &= 5982.4\,\mathrm{MPa} \\
R_{B} &= 26.462 \\
F_{bE} &= \frac{k_{E} \cdot E_{min}'}{R_{B}^{2}} = \frac{1.2 \cdot 5982.4\,\mathrm{MPa}}{26.462^{2}} = 10.252\,\mathrm{MPa}
\end{aligned}
$$

*Reference: 2018awca, equation Sec. 3.3.3.8, FbE defined under Eq. 3.3-6, printed p. 17*

**Beam stability factor CL (axis y)** (`tb.fx.cl.y`, formula)

$$
\begin{aligned}
F_{bE} &= 10.252\,\mathrm{MPa} \\
F_{b}^{\ast} &= 12.861\,\mathrm{MPa} \\
k_{1} &= 1.9 \\
k_{2} &= 0.95 \\
C_{L} &= \operatorname{min}\left(1, \frac{1 + \frac{F_{bE}}{F_{b}^{\ast}}}{k_{1}} - \sqrt{\left(\frac{1 + \frac{F_{bE}}{F_{b}^{\ast}}}{k_{1}}\right)^{2} - \frac{\frac{F_{bE}}{F_{b}^{\ast}}}{k_{2}}}\right) = \operatorname{min}\left(1, \frac{1 + \frac{10.252\,\mathrm{MPa}}{12.861\,\mathrm{MPa}}}{1.9} - \sqrt{\left(\frac{1 + \frac{10.252\,\mathrm{MPa}}{12.861\,\mathrm{MPa}}}{1.9}\right)^{2} - \frac{\frac{10.252\,\mathrm{MPa}}{12.861\,\mathrm{MPa}}}{0.95}}\right) = 0.71012
\end{aligned}
$$

*Reference: 2018awca, equation Eq. 3.3-6, printed p. 17*

**Bending design value adjusted by the standard's factors (axis y)** (`tb.fx.fb_prime_base.y`, solver)

$$
\begin{aligned}
F_{b} &= 6.2053\,\mathrm{MPa} \\
C_{L} &= 0.71012 \\
C_{F} &= 1.2 \\
C_{V} &= 1 \\
F_{b,0}' &= 5.2878\,\mathrm{MPa}
\end{aligned}
$$

*Reference: 2018awca, table Sec. 2.3 (printed pp. 10-11) and Table 4.3.1, printed p. 29*

