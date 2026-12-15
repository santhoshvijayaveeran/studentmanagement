---
name: "SANZA University — Official Email Design System"
description: "Formal academic email template design system for SANZA UNIVERSITY (Deemed-to-be University), pairing deep navy blue and muted gold with classic academic serif and crisp sans-serif typography."
---

## Overview

The **SANZA UNIVERSITY Official Email Design System** governs all formal institutional email communications sent to applicants, students, faculty members, and administrative personnel. The aesthetic is **prestigious, formal, minimal, and authoritative**, evoking the permanence of a leading higher education institution without promotional clutter, marketing gimmicks, or generic corporate styling.

Every template is engineered for a **600px maximum desktop width** and **100% responsive mobile width**, resting on a soft cool-slate email client backdrop (`#F3F6FA`) with a crisp white (`#FFFFFF`) content sheet, anchored by a deep navy blue (`#102B4E`) institutional header and footer separated by refined gold (`#C5A45D`) accents.

## Colors

Navy blue is the dominant institutional color, gold serves strictly as a refined academic accent and structural divider, and pure white forms the main reading surface. Semantic status colors (restrained green and amber) are reserved exclusively for examination result indicators.

```yaml
colors:
  primary-navy: "#102B4E"
  on-primary-navy: "#FFFFFF"
  secondary-navy: "#173D68"
  on-secondary-navy: "#FFFFFF"
  royal-blue: "#234F7D"
  on-royal-blue: "#FFFFFF"
  premium-gold: "#C5A45D"
  light-gold: "#E8D7A6"
  surface: "#FFFFFF"
  on-surface: "#202B3C"
  canvas-bg: "#F3F6FA"
  light-blue: "#EAF1F9"
  on-light-blue: "#102B4E"
  text-dark: "#202B3C"
  text-secondary: "#64748B"
  text-muted: "#475569"
  border-subtle: "#DCE4EE"
  success-bg: "#ECFDF5"
  success-text: "#15803D"
  warning-bg: "#FFFBEB"
  warning-text: "#B45309"
```

## Typography

**Playfair Display** carries the university wordmark, official email headings, and major section titles to establish academic authority. **Inter** handles all body copy, structured metadata tables, labels, and footer information for crisp legibility across desktop and mobile email clients.

```yaml
typography:
  university-name:
    fontFamily: "Playfair Display"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 34px
    letterSpacing: -0.3px
  email-heading:
    fontFamily: "Playfair Display"
    fontSize: 26px
    fontWeight: 700
    lineHeight: 34px
    letterSpacing: -0.25px
  section-heading:
    fontFamily: "Playfair Display"
    fontSize: 19px
    fontWeight: 700
    lineHeight: 26px
    letterSpacing: 0px
  card-title:
    fontFamily: "Inter"
    fontSize: 15px
    fontWeight: 700
    lineHeight: 22px
    letterSpacing: 0.2px
  body-lg:
    fontFamily: "Inter"
    fontSize: 15px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  body-md:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 22px
    letterSpacing: 0px
  label-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0.8px
  caption-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0px
```

## Layout & Spacing

Templates use a **Fixed-Max-Width (600px)** single-column email structure centered inside a `#F3F6FA` outer canvas, scaling fluidly to `100%` width on mobile viewports. Generous vertical breathing room and a strict `4px` / `8px` spacing scale maintain clean alignment across Gmail, Outlook, and mobile clients.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 28px
  page-margin: 32px
```

## Elevation & Depth

Depth is achieved through **crisp 1px hairline borders** (`#DCE4EE`) and **subtle tonal layering** (`#FFFFFF` content sheet over `#F3F6FA` canvas, with `#EAF1F9` light-blue information cards) rather than heavy drop shadows. Only the outer 600px email sheet carries a minimal ambient shadow (`0 2px 12px rgba(16, 43, 78, 0.06)`) to lift it gently from the email client background.

## Shapes

Corner radii are restrained and architectural. The outer email container, structured information cards, and primary CTA buttons use subtle, formal rounding (`4px` to `8px`) that renders reliably across email clients.

```yaml
rounded:
  none: 0px
  sm: 4px
  DEFAULT: 6px
  md: 8px
  full: 9999px
```

## Motion & Micro-interaction

Because email clients do not support complex animations, motion is limited to subtle hover color transitions on primary CTA buttons and text links when viewed in webmail clients.

```yaml
motion:
  link-hover:
    duration: 150ms
    delay: 0ms
    timingFunction: ease-out
```

## Voice & Content Strategy

- **Tone of voice:** Authoritative, respectful, clear, and formal. Avoid marketing hype, exclamation-heavy copy (except where celebrating an official admission offer), emojis, or casual phrasing.
- **Capitalisation:** Official communication labels and primary CTA buttons use uppercase with tracked letter-spacing (`0.8px`). Headings use title case or formal uppercase as specified per template; body copy uses sentence case.
- **Variable Placeholders:** Realistic sample content is paired with clean Django-compatible placeholder indicators where appropriate so templates are immediately reviewable and ready for backend integration.
- **Do's and Don'ts:**
  - **Do** keep every email within `600px` max width on desktop and `100%` on mobile.
  - **Do** use navy blue (`#102B4E`) as the dominant color, gold (`#C5A45D`) as a refined accent, and white (`#FFFFFF`) as the reading background.
  - **Don't** use emojis, neon colors, excessive gradients, glassmorphism, decorative illustrations, or oversized marketing buttons.
