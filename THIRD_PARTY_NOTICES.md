# Third-party notices

Code or data borrowed from other projects is listed here with its license.
MIT: copyright and license notice kept. Apache-2.0: license and NOTICE kept, changes marked.

Ideas (not code) taken from other projects are credited in `docs/architecture.md`.

## Code

- **Lit** (`lit`, `lit-html`, `lit-element`, `@lit/reactive-element`), bundled unchanged into
  `custom_components/soil_mate/frontend/soil-mate-cards.js` (the cards, built from `cards/`).
  BSD 3-Clause License; the bundle keeps the packages' license comments at its end.

```text
BSD 3-Clause License

Copyright (c) 2017 Google LLC. All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from
   this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

The cards' layout follows the idea of the flower card (Olen/lovelace-flower-card, GPL-3.0); no code
or assets were taken from it.

## Data

- **Species library** (`custom_components/soil_mate/library/*.json`) is original text written for
  this project and licensed CC BY 4.0. Each profile lists the horticultural pages its values are
  based on (RHS, NC State Extension Plant Toolbox, NYBG, Clemson HGIC, UF/IFAS Gardening Solutions, Iowa State and Penn State
  Extension). No text or database content was copied from them.
- **GBIF** (`gbif_key` fields and runtime name matching): GBIF Backbone Taxonomy, GBIF Secretariat,
  CC BY 4.0, https://www.gbif.org.
- **Species photos** are not part of the repository: an installation with OpenPlantbook credentials
  downloads the photo OpenPlantbook names in its plant record (https://open.plantbook.io), once per
  species, and shows OpenPlantbook as its source (status attribute `photo_source`, D-089).
  OpenPlantbook gives no author or licence for its photos.
