---
name: Academic Nexus
colors:
  surface: '#faf8ff'
  surface-dim: '#d2d9f4'
  surface-bright: '#faf8ff'
  surface-container-lowest: '#ffffff'
  surface-container-low: '#f2f3ff'
  surface-container: '#eaedff'
  surface-container-high: '#e2e7ff'
  surface-container-highest: '#dae2fd'
  on-surface: '#131b2e'
  on-surface-variant: '#4a4455'
  inverse-surface: '#283044'
  inverse-on-surface: '#eef0ff'
  outline: '#7b7487'
  outline-variant: '#ccc3d8'
  surface-tint: '#732ee4'
  primary: '#630ed4'
  on-primary: '#ffffff'
  primary-container: '#7c3aed'
  on-primary-container: '#ede0ff'
  inverse-primary: '#d2bbff'
  secondary: '#4648d4'
  on-secondary: '#ffffff'
  secondary-container: '#6063ee'
  on-secondary-container: '#fffbff'
  tertiary: '#005479'
  on-tertiary: '#ffffff'
  tertiary-container: '#006d9c'
  on-tertiary-container: '#cfe9ff'
  error: '#ba1a1a'
  on-error: '#ffffff'
  error-container: '#ffdad6'
  on-error-container: '#93000a'
  primary-fixed: '#eaddff'
  primary-fixed-dim: '#d2bbff'
  on-primary-fixed: '#25005a'
  on-primary-fixed-variant: '#5a00c6'
  secondary-fixed: '#e1e0ff'
  secondary-fixed-dim: '#c0c1ff'
  on-secondary-fixed: '#07006c'
  on-secondary-fixed-variant: '#2f2ebe'
  tertiary-fixed: '#c9e6ff'
  tertiary-fixed-dim: '#89ceff'
  on-tertiary-fixed: '#001e2f'
  on-tertiary-fixed-variant: '#004c6e'
  background: '#faf8ff'
  on-background: '#131b2e'
  surface-variant: '#dae2fd'
typography:
  display:
    fontFamily: Plus Jakarta Sans
    fontSize: 3rem
    fontWeight: '700'
    lineHeight: 3.5rem
    letterSpacing: -0.025em
  headline-lg:
    fontFamily: Plus Jakarta Sans
    fontSize: 2rem
    fontWeight: '700'
    lineHeight: 2.5rem
    letterSpacing: -0.02em
  headline-lg-mobile:
    fontFamily: Plus Jakarta Sans
    fontSize: 1.625rem
    fontWeight: '700'
    lineHeight: 2.125rem
    letterSpacing: -0.015em
  headline-md:
    fontFamily: Plus Jakarta Sans
    fontSize: 1.5rem
    fontWeight: '600'
    lineHeight: 2rem
    letterSpacing: -0.015em
  headline-sm:
    fontFamily: Plus Jakarta Sans
    fontSize: 1.25rem
    fontWeight: '600'
    lineHeight: 1.75rem
    letterSpacing: -0.01em
  title-lg:
    fontFamily: Inter
    fontSize: 1.125rem
    fontWeight: '600'
    lineHeight: 1.5rem
    letterSpacing: -0.01em
  title-md:
    fontFamily: Inter
    fontSize: 1rem
    fontWeight: '600'
    lineHeight: 1.5rem
  body-lg:
    fontFamily: Inter
    fontSize: 1rem
    fontWeight: '400'
    lineHeight: 1.625rem
  body-md:
    fontFamily: Inter
    fontSize: 0.875rem
    fontWeight: '400'
    lineHeight: 1.375rem
  body-sm:
    fontFamily: Inter
    fontSize: 0.75rem
    fontWeight: '400'
    lineHeight: 1.125rem
  label-lg:
    fontFamily: Inter
    fontSize: 0.875rem
    fontWeight: '600'
    lineHeight: 1.25rem
    letterSpacing: 0.01em
  label-md:
    fontFamily: Inter
    fontSize: 0.75rem
    fontWeight: '500'
    lineHeight: 1rem
    letterSpacing: 0.02em
  label-sm:
    fontFamily: Inter
    fontSize: 0.6875rem
    fontWeight: '600'
    lineHeight: 0.875rem
    letterSpacing: 0.04em
rounded:
  sm: 0.25rem
  DEFAULT: 0.5rem
  md: 0.75rem
  lg: 1rem
  xl: 1.5rem
  full: 9999px
spacing:
  gutter: 1.5rem
  gutter-mobile: 1rem
  margin: 2rem
  margin-mobile: 1rem
  space-xs: 0.5rem
  space-sm: 0.75rem
  space-md: 1rem
  space-lg: 1.5rem
  space-xl: 2rem
---

## Brand & Style

This design system defines an authoritative, progressive, and frictionless ERP ecosystem tailored for modern higher education institutions. Balancing institutional trust with cutting-edge SaaS efficiency, the interface blends deep architectural foundations with precise modern ergonomics. 

The aesthetic is Modern Enterprise: a deep, focused slate-indigo frame anchoring a luminous, airy operational canvas. Contrast drives intent—administrative depth is juxtaposed with vibrant, luminous violet-to-indigo gradient energy that clarifies user progress, active states, and primary flows. The emotional tone is decisive, calm, and intelligent, engineered to eliminate administrative cognitive load while projecting high-tier academic distinction.

## Colors

The palette establishes a clear architectural hierarchy. The shell is anchored by deep navy and dark indigo values (`#0B1120`, `#0F172A`), creating an immersive, distraction-free environment for institutional navigation and high-density menus. 

The main administrative canvas shifts to a bright, low-strain light slate foundation (`#F8FAFC`, `#F1F5F9`), overlaid with crisp white card surfaces (`#FFFFFF`) delineated by disciplined slate perimeter lines (`#E2E8F0`). 

Interactive and forward-moving actions leverage a luminous gradient spanning vibrant indigo (`#6366F1`) to deep royal violet (`#7C3AED` and `#8B5CF6`). For academic data density, clear semantic tokens provide immediate state recognition:
- **Success:** Emerald (`#10B981`) for fee completions, passing grades, active terms.
- **Warning:** Amber (`#F59E0B`) for pending approvals, attendance alerts, payment warnings.
- **Critical / Error:** Rose (`#F43F5E`) for past-due compliance, administrative blocks, academic probation.
- **Informational:** Sky Blue (`#0EA5E9`) for scheduling updates, enrollment notices, prerequisite links.

## Typography

The typographic hierarchy couples **Plus Jakarta Sans** for structural headlines with **Inter** for data-dense interfaces, forms, and general content. Plus Jakarta Sans brings modern, geometric warmth and distinct collegiate executive authority to page titles, metric card numbers, and modal headers.

Inter handles administrative density, tabular grade reporting, student rosters, and navigational menus. Its clean vertical metrics and unambiguous glyph structures maintain high legibility even under condensed table and dashboard configurations.

## Layout & Spacing

The layout employs an asymmetric, responsive fluid grid framework built around an 8px base rhythmic cadence.

- **Desktop (1280px+):** Collapsible persistent dark sidebar (`260px` standard, `72px` minimized) accompanied by a 12-column fluid data grid. Column gutters measure `1.5rem` (`24px`) with `2rem` (`32px`) external margins.
- **Tablet (768px – 1279px):** Sidebar retracts into a condensed icon rail or slide-over drawer. Content shifts to an 8-column layout with `1.5rem` gutters and `1.5rem` margins.
- **Mobile (<768px):** Single-column stacked stream with a bottom app bar or hidden swipe drawer, using `1rem` gutters and `1rem` canvas margins.

Spatial intervals rely exclusively on the `0.5rem` (`8px`) increment scale. Internal component layout preserves breathing room without ballooning vertical scroll, enabling high-yield tabular review across complex student and faculty rosters.

## Elevation & Depth

Visual depth is achieved through structural layering and soft, diffused ambient lighting rather than heavy drop shadows:

- **Level 0 (Floor Canvas):** Neutral cool foundation (`#F8FAFC`) with no elevation.
- **Level 1 (Card & Module Surfaces):** Solid white (`#FFFFFF`) with a 1px slate structural line (`#E2E8F0`) and an ambient tinted shadow: `0 1px 3px 0 rgba(15, 23, 42, 0.04), 0 1px 2px -1px rgba(15, 23, 42, 0.02)`.
- **Level 2 (Hover States & Elevated Widgets):** Card elevations during user focus shift to `0 10px 15px -3px rgba(15, 23, 42, 0.05), 0 4px 6px -4px rgba(15, 23, 42, 0.03)` with border illumination shifting toward Indigo tint (`#C7D2FE`).
- **Level 3 (Modals, Overlays, Command Center):** Full floating context accompanied by a tinted backdrop scrim (`#0B1120` at 60% opacity) and heavy ambient dispersion: `0 20px 25px -5px rgba(15, 23, 42, 0.08), 0 8px 10px -6px rgba(15, 23, 42, 0.04)`.
- **Sidebar Depth:** Deep Indigo-Navy base (`#0B1120`) uses high-contrast inner borders (`#1E293B`) to establish a firm visual boundary against the light main frame.

## Shapes

The design system standardizes on a balanced, approachable geometric language centered on level 2 curvature (`0.5rem` / `8px` default). This maintains crisp, dependable software structures while avoiding overly stark, brutalist edges.

- **Inputs, Buttons, and Cards:** Default to `0.5rem` (`8px`) border radius.
- **Grouped Panels & Modals:** Utilize `rounded-lg` (`1rem` / `16px`) for larger structural frames.
- **Navigation Indicators, Badges, and Status Chips:** Employ full-pill contours (`9999px`) to create clear optical contrast against rectangular card layouts and data grids.

## Components

### Buttons
- **Primary:** Linear gradient background (`to right, #6366F1, #7C3AED`), white text, semi-bold typography. On hover, subtle vertical brightness shift and gentle lift shadow (`0 4px 12px rgba(124, 58, 237, 0.25)`).
- **Secondary:** White surface, slate border (`#E2E8F0`), neutral text (`#334155`). On hover, background shifts to `#F8FAFC` and border deepens to `#CBD5E1`.
- **Ghost/Tertiary:** Transparent fill, slate neutral text, subtle `#F1F5F9` background on hover.
- **Sidebar Nav Buttons:** Pill-shaped (`rounded-full`), padded `10px 16px`. Active item features gradient `#6366F1` to `#7C3AED` with white text and an ambient purple glow; inactive items maintain muted slate (`#94A3B8`) transitioning to `#F1F5F9` on `#1E293B` hover states.

### Status Chips & Badges
- Fully rounded pills (`rounded-full`) with uppercase or semi-bold micro-labels (`label-sm`).
- **Composition:** 10% tinted transparent background paired with a 100% saturation solid text color (e.g., Success: `#ECFDF5` background, `#059669` text, optional 1px border `#A7F3D0`).
- **Academic Contexts:** GPA honors, attendance health, registration holds, payment clearances.

### Cards & Metrics
- Pure white fill (`#FFFFFF`), single-pixel border (`#E2E8F0`), `rounded-lg` (16px) perimeter.
- Metric cards pair a bold `display` or `headline-lg` numeric value with a top-right icon badge enveloped in an indigo-to-violet pastel wash (`#EEF2FF`).

### Input Fields & Controls
- Height standardized to `40px` (standard) and `32px` (compact data entry). Slate border (`#CBD5E1`) over white or soft slate canvas.
- Focus state replaces neutral borders with an active violet ring: `box-shadow: 0 0 0 3px rgba(124, 58, 237, 0.15)`, border `#7C3AED`.
- Checkboxes and radio buttons use violet accent fills (`#7C3AED`) on active selection with clean white glyph indicators.

### Lists & Data Tables
- Sticky headers on muted slate (`#F8FAFC`) with uppercase tracking labels (`label-sm`).
- Row divider lines use ultra-thin `#F1F5F9`. Hover states tint the whole row in `#F8FAFC` with left-side violet focus markers.

### Domain-Specific Components
- **Student Roster Strip:** Compact list component containing avatar initials in indigo-violet ring, dual-line metadata (Major + Student ID), and a right-aligned semantic badge.
- **Academic Schedule Matrix:** Time-slot grid with translucent violet/sky blue class blocks displaying room, instructor, and conflict warning flags.