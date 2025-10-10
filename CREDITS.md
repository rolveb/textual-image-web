# Credits and Acknowledgments

## Authors

**Primary Author**: Rolv Erlend Bredesen (@rolveb)
- Original concept and implementation
- Architecture design and integration
- Can void AGPL restrictions for this package

**AI Assistant**: Claude Sonnet (Anthropic)
- Code generation and optimization
- Documentation and testing assistance
- Architecture consultation

## Dependencies and Legal Status

### Core Dependencies
- **Textual** (MIT License) - Modern Text User Interface framework by Will McGugan and the Textualize team
  - Repository: https://github.com/Textualize/textual
  - Copyright (c) 2021-2024 Will McGugan
  - License: MIT (fully compatible)

- **Rich** (MIT License) - Rich text and beautiful formatting in the terminal by Will McGugan
  - Repository: https://github.com/Textualize/rich
  - Copyright (c) 2020-2024 Will McGugan
  - License: MIT (fully compatible)

- **Pillow** (MIT-CMU License) - Python Imaging Library (Fork)
  - Repository: https://github.com/python-pillow/Pillow
  - Copyright (c) 1997-2011 by Secret Labs AB
  - Copyright (c) 1995-2011 by Fredrik Lundh and contributors
  - License: MIT-CMU (fully compatible)

### GPL Dependency Status
- **textual-image** by Simon Hayessen (@lnqs)
  - Repository: https://github.com/lnqs/textual-image
  - Current License: LGPL-3.0
  - **Legal Flexibility**: This package can be voided of ALL GPL restrictions if:
    1. The upstream author (Simon Hayessen) agrees to void/change the LGPL-3.0 license
    2. Both parties agree to more permissive licensing terms
  - Used as: Library dependency for terminal image rendering

## License Flexibility Statement

**Important Legal Note**: 

This project has been designed with maximum license flexibility in mind:

1. **Primary author (rolveb) can void AGPL** for this specific package
2. **Upstream GPL dependency** (textual-image) could potentially be voided by its author
3. **All other dependencies use MIT or MIT-compatible licenses**

If the textual-image author agrees to license changes, this entire project could be released under MIT license without any copyleft restrictions.

## Special Thanks

- **Will McGugan** and the **Textualize Team** for creating the exceptional Textual framework
- **Simon Hayessen (@lnqs)** for the textual-image library that makes terminal graphics possible
- The **Python Imaging Library (Pillow)** team for essential image processing capabilities
- The broader **Python community** for fostering high-quality open-source tools

## Contributing

This project welcomes contributions. When contributing:

1. Ensure compatibility with MIT licensing goals
2. Add appropriate attribution for any third-party code
3. Follow existing code style and documentation standards
4. Include tests for new functionality

## Potential License Scenarios

**Current Status**: MIT with LGPL-3.0 dependency
**Ideal Status**: Full MIT if upstream agrees to license flexibility
**Fallback**: Current licensing is legally compliant for library usage under LGPL-3.0 terms