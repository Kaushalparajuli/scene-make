#!/usr/bin/env python3
"""
Python Script to Create Python Files from Text with Proper Indentation
Author: Assistant
Description: Handles various text sources and creates properly indented Python files
"""

import textwrap
import ast
import os
import sys
import argparse
import re
import logging
from pathlib import Path
from typing import Optional, Union

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class PythonFileCreator:
    """Class to handle creation of Python files from text with proper indentation."""
    
    def __init__(self):
        self.supported_extensions = ['.py']
    
    def normalize_indentation(self, code: str, indent_size: int = 4) -> str:
        """
        Normalize indentation in Python code, handling inconsistent indentation.
        
        Args:
            code: Raw Python code as string
            indent_size: Number of spaces for indentation (default: 4)
            
        Returns:
            Normalized Python code with proper indentation
        """
        logger.info("Normalizing indentation...")
        
        # Convert tabs to spaces first
        code = code.expandtabs(indent_size)
        
        # Split into lines
        lines = code.split('\n')
        
        # Remove empty lines at start and end
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()
        
        if not lines:
            return ""
        
        # Find the minimum indentation of non-empty lines
        min_indent = float('inf')
        for line in lines:
            if line.strip():  # Only consider non-empty lines
                indent = len(line) - len(line.lstrip())
                min_indent = min(min_indent, indent)
        
        if min_indent == float('inf'):
            min_indent = 0
        
        # Remove the common minimum indentation
        normalized_lines = []
        for line in lines:
            if line.strip():  # Non-empty line
                normalized_lines.append(line[min_indent:])
            else:  # Empty line
                normalized_lines.append('')
        
        # Re-parse and fix indentation using AST
        normalized = '\n'.join(normalized_lines)
        
        try:
            # Try to parse and reformat with consistent indentation
            tree = ast.parse(normalized)
            # If parsing succeeds, the indentation is valid
            logger.info("Indentation normalized successfully")
            return normalized
        except SyntaxError:
            # If parsing fails, try more aggressive normalization
            logger.warning("Initial normalization failed, trying alternative approach...")
            return self._fix_inconsistent_indentation(normalized, indent_size)
    
    def _fix_inconsistent_indentation(self, code: str, indent_size: int = 4) -> str:
        """
        Fix inconsistent indentation by analyzing Python structure.
        
        Args:
            code: Python code with inconsistent indentation
            indent_size: Number of spaces for each indentation level
            
        Returns:
            Code with fixed indentation
        """
        lines = code.split('\n')
        fixed_lines = []
        indent_level = 0
        
        for i, line in enumerate(lines):
            stripped = line.strip()
            if not stripped:
                fixed_lines.append('')
                continue
            
            # Determine if this line should decrease indent
            if any(stripped.startswith(keyword) for keyword in ['except', 'elif', 'else', 'finally']):
                indent_level = max(0, indent_level - 1)
            elif any(stripped.startswith(keyword) for keyword in ['def ', 'class ', 'if ', 'for ', 'while ', 'try:', 'with ', 'elif ', 'else:']):
                # These might be at current level, check next line to see if we should increase
                pass
            elif i > 0 and any(lines[i-1].strip().endswith(char) for char in [':', '(']):
                # Previous line ended with : or (, so we might need to indent
                pass
            
            # Add the line with current indentation
            fixed_lines.append(' ' * (indent_level * indent_size) + stripped)
            
            # Determine if next line should be indented more
            if stripped.endswith(':') and not any(stripped.startswith(keyword) for keyword in ['else:', 'elif', 'except', 'finally']):
                indent_level += 1
            elif stripped.startswith(('return', 'break', 'continue', 'raise', 'pass')):
                # These statements might end a block
                if i < len(lines) - 1:
                    next_stripped = lines[i + 1].strip()
                    if next_stripped and not any(next_stripped.startswith(kw) for kw in ['except', 'elif', 'else', 'finally']):
                        indent_level = max(0, indent_level - 1)
        
        return '\n'.join(fixed_lines)
    
    def extract_code_from_markdown(self, text: str) -> str:
        """
        Extract Python code from markdown code blocks.
        
        Args:
            text: Text that may contain markdown code blocks
            
        Returns:
            Extracted Python code
        """
        # Look for ```python code blocks
        python_match = re.search(r'```python\s*\n(.*?)```', text, re.DOTALL | re.IGNORECASE)
        if python_match:
            logger.info("Found Python code block in markdown")
            return python_match.group(1)
        
        # Look for generic ``` code blocks
        code_match = re.search(r'```\s*\n(.*?)```', text, re.DOTALL)
        if code_match:
            logger.info("Found generic code block in markdown")
            return code_match.group(1)
        
        # Return original text if no code blocks found
        logger.info("No markdown code blocks found, using original text")
        return text
    
    def validate_python_syntax(self, code: str) -> tuple[bool, str]:
        """
        Validate Python syntax.
        
        Args:
            code: Python code to validate
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            ast.parse(code)
            logger.info("Python syntax validation successful")
            return True, ""
        except SyntaxError as e:
            error_msg = f"Syntax error at line {e.lineno}: {e.msg}"
            logger.error(f"Python syntax validation failed: {error_msg}")
            return False, error_msg
        except Exception as e:
            error_msg = f"Unexpected error during validation: {str(e)}"
            logger.error(error_msg)
            return False, error_msg
    
    def clean_and_format_code(self, code: str, remove_imports: bool = False) -> str:
        """
        Clean and format Python code.
        
        Args:
            code: Raw Python code
            remove_imports: Whether to remove import statements
            
        Returns:
            Cleaned and formatted code
        """
        logger.info("Cleaning and formatting code...")
        
        # Extract from markdown if present
        code = self.extract_code_from_markdown(code)
        
        # Normalize indentation
        code = self.normalize_indentation(code)
        
        if remove_imports:
            # Remove import statements
            lines = []
            for line in code.split('\n'):
                if not line.strip().startswith(('import ', 'from ')):
                    lines.append(line)
            code = '\n'.join(lines)
            # Re-normalize after removing lines
            code = self.normalize_indentation(code)
        
        return code
    
    def create_python_file(
        self, 
        code: str, 
        output_path: Union[str, Path], 
        validate: bool = True,
        overwrite: bool = False,
        add_header: bool = True
    ) -> bool:
        """
        Create a Python file from code text.
        
        Args:
            code: Python code as string
            output_path: Path where to save the file
            validate: Whether to validate syntax before saving
            overwrite: Whether to overwrite existing files
            add_header: Whether to add a header comment
            
        Returns:
            True if file created successfully, False otherwise
        """
        output_path = Path(output_path)
        
        # Ensure .py extension
        if output_path.suffix != '.py':
            output_path = output_path.with_suffix('.py')
        
        # Check if file exists
        if output_path.exists() and not overwrite:
            logger.error(f"File {output_path} already exists. Use --overwrite to replace it.")
            return False
        
        # Create directory if it doesn't exist
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Clean and format the code
        cleaned_code = self.clean_and_format_code(code)
        
        # Validate syntax if requested
        if validate:
            is_valid, error_msg = self.validate_python_syntax(cleaned_code)
            if not is_valid:
                logger.error(f"Code validation failed: {error_msg}")
                return False
        
        # Add header if requested
        if add_header:
            header = f'''#!/usr/bin/env python3
"""
Auto-generated Python file
Created from text input
File: {output_path.name}
"""

'''
            cleaned_code = header + cleaned_code
        
        # Write to file
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(cleaned_code)
            
            logger.info(f"Python file created successfully: {output_path}")
            return True
            
        except Exception as e:
            logger.error(f"Error writing to file {output_path}: {str(e)}")
            return False
    
    def create_from_text_file(
        self, 
        input_file: Union[str, Path], 
        output_file: Union[str, Path] = None,
        **kwargs
    ) -> bool:
        """
        Create Python file from a text file.
        
        Args:
            input_file: Path to input text file
            output_file: Path to output Python file (optional)
            **kwargs: Additional arguments for create_python_file
            
        Returns:
            True if successful, False otherwise
        """
        input_path = Path(input_file)
        
        if not input_path.exists():
            logger.error(f"Input file not found: {input_path}")
            return False
        
        # Read input file
        try:
            with open(input_path, 'r', encoding='utf-8') as f:
                code = f.read()
        except Exception as e:
            logger.error(f"Error reading input file: {str(e)}")
            return False
        
        # Determine output file name
        if output_file is None:
            output_file = input_path.with_suffix('.py')
        
        return self.create_python_file(code, output_file, **kwargs)

def main():
    """Main function for command line interface."""
    parser = argparse.ArgumentParser(
        description="Create Python files from text with proper indentation"
    )
    
    # Input options
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument(
        '-f', '--file',
        help="Input text file path"
    )
    input_group.add_argument(
        '-t', '--text',
        help="Direct text input"
    )
    input_group.add_argument(
        '-i', '--interactive',
        action='store_true',
        help="Interactive mode - enter text manually"
    )
    
    # Output options
    parser.add_argument(
        '-o', '--output',
        required=True,
        help="Output Python file path"
    )
    
    # Formatting options
    parser.add_argument(
        '--no-validate',
        action='store_true',
        help="Skip syntax validation"
    )
    parser.add_argument(
        '--overwrite',
        action='store_true',
        help="Overwrite existing files"
    )
    parser.add_argument(
        '--no-header',
        action='store_true',
        help="Don't add header comment"
    )
    parser.add_argument(
        '--remove-imports',
        action='store_true',
        help="Remove import statements"
    )
    
    # Verbose output
    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help="Enable verbose logging"
    )
    
    args = parser.parse_args()
    
    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Create file creator instance
    creator = PythonFileCreator()
    
    # Get input code
    code = ""
    
    if args.file:
        # Read from file
        try:
            with open(args.file, 'r', encoding='utf-8') as f:
                code = f.read()
            logger.info(f"Read code from file: {args.file}")
        except Exception as e:
            logger.error(f"Error reading file {args.file}: {str(e)}")
            return 1
    
    elif args.text:
        # Direct text input
        code = args.text
        logger.info("Using direct text input")
    
    elif args.interactive:
        # Interactive mode
        print("Enter your Python code (press Ctrl+D when finished):")
        try:
            code = sys.stdin.read()
            logger.info("Code entered interactively")
        except KeyboardInterrupt:
            print("\nOperation cancelled.")
            return 1
    
    if not code.strip():
        logger.error("No code provided")
        return 1
    
    # Handle remove imports
    if args.remove_imports:
        code = creator.clean_and_format_code(code, remove_imports=True)
    
    # Create the Python file
    success = creator.create_python_file(
        code=code,
        output_path=args.output,
        validate=not args.no_validate,
        overwrite=args.overwrite,
        add_header=not args.no_header
    )
    
    return 0 if success else 1

# Example usage functions
def example_usage():
    """Show example usage of the PythonFileCreator class."""
    creator = PythonFileCreator()
    
    # Example 1: Basic usage
    code1 = '''
        def hello_world():
            print("Hello, World!")
            for i in range(3):
                print(f"Count: {i}")
        
        if __name__ == "__main__":
            hello_world()
    '''
    
    print("Example 1: Creating file from indented text")
    creator.create_python_file(code1, "example1.py")
    
    # Example 2: From markdown
    code2 = '''
    Here's some Python code:
    
    ```python
    import os
    import sys
    
    def main():
        print("This is from markdown!")
        return 0
    
    if __name__ == "__main__":
        main()
    ```
    
    That's the code.
    '''
    
    print("Example 2: Creating file from markdown")
    creator.create_python_file(code2, "example2.py")
    
    # Example 3: No validation
    code3 = '''
    # This might have syntax errors
    def broken_function(
        print("Missing closing parenthesis")
    '''
    
    print("Example 3: Creating file without validation")
    creator.create_python_file(code3, "example3.py", validate=False)

if __name__ == "__main__":
    if len(sys.argv) == 1:
        print("Python File Creator - Text to Python File Converter")
        print("=" * 50)
        print("\nUsage examples:")
        print("python text_to_python_file.py -f input.txt -o output.py")
        print("python text_to_python_file.py -t 'print(\"hello\")' -o hello.py")
        print("python text_to_python_file.py -i -o interactive.py")
        print("\nFor full help: python text_to_python_file.py --help")
        print("\nRunning example usage...")
        example_usage()
    else:
        sys.exit(main())The following snippets may be helpful:
From app/routes/script.py in local codebase:
```
Line 29:      def _sanitize_and_validate_code(code: str) -> str:
Line 30:          """Sanitizes and validates the AI-generated Python code."""
Line 31:          # A more robust regex to find python code in markdown blocks
Line 32:          code_match = re.search(r'\`\`\`(?:python)?\s*\n(.*?)\n\`\`\`', code, re.DOTALL)
Line 33:          if code_match:
Line 34:              code = code_match.group(1)
Line 35:      
Line 36:          # Dedent the code once to handle indentation from the AI
Line 37:          dedented_code = textwrap.dedent(code)
Line 38:      
Line 39:          # Remove import statements and construct method definition
Line 40:          lines = []
Line 41:          for line in dedented_code.split('\n'):
Line 42:              # Only include lines that are not boilerplate
Line 43:              if not line.strip().startswith(('import', 'from', 'def construct')):
Line 44:                  lines.append(line)
Line 45:          
Line 46:          # Join the lines and strip leading/trailing whitespace
Line 47:          cleaned_code = '\n'.join(lines).strip()
Line 48:      
Line 49:          # Skip validation if the code is empty
Line 50:          if not cleaned_code:
Line 51:              return cleaned_code
```

From app/routes/script.py in local codebase:
```
Line 215:     scene_name = f"Scene{scene.id}"
Line 216:         
Line 217:         with tempfile.TemporaryDirectory() as temp_dir:
Line 218:             file_path = os.path.join(temp_dir, f"{scene_name}.py")
Line 219:             
Line 220:             indented_code = textwrap.indent(validated_code, '    ')
Line 221:     
Line 222:             manim_code = f'''from manim import *
Line 223:     class {scene_name}(Scene):
Line 224:         def construct(self):
Line 225:     {indented_code}
Line 226:     '''
Line 227:             logging.info(f"Writing Manim code to {file_path}:\n{manim_code}")
Line 228:     
Line 229:             with open(file_path, "w") as f:
Line 230:                 f.write(manim_code)
Line 231:     
Line 232:             media_dir = os.path.join(temp_dir, "media")
```

From app/routes/script.py in local codebase:
```
Line 53:      # For validation, wrap the code in a function to create a valid context
Line 54:          test_code = f"def test_construct():\n{textwrap.indent(cleaned_code, '    ')}"
Line 55:          
Line 56:          # Validate syntax in the proper context
Line 57:          try:
Line 58:              ast.parse(test_code)
Line 59:          except SyntaxError as e:
Line 60:              # Raise a more specific error if the code is invalid
Line 61:              raise ValueError(f"Invalid Python syntax in generated code: {e}")
Line 62:      
Line 63:          return cleaned_code
Line 64:      
Line 65:      @script_bp.route('/scripts')
Line 66:      @login_required
Line 67:      def scripts():
Line 68:          scripts = Script.query.all()
Line 69:          return render_template('scripts/scripts.html', scripts=scripts, user=current_user)
Line 70:      
Line 71:      @script_bp.route('/script/<int:script_id>')
Line 72:      @login_required
Line 73:      def script_detail(script_id):
Line 74:          script = Script.query.get_or_404(script_id)
Line 75:          return render_template('scripts/script_detail.html', script=script, user=current_user)
```



##### Python

```
data = {
    "stringExample": "Hello, World!",
    "booleanExample": True,
    "numberExample": 3.14159265,
    "dateExample": datetime.datetime.now(tz=datetime.timezone.utc),
    "arrayExample": [5, True, "hello"],
    "nullExample": None,
    "objectExample": {"a": 5, "b": True},
}

db.collection("data").document("one").set(data)
snippets.py
```

```
guard let pages = annotation["pages"] as? [[String: Any]] else { return }
for page in pages {
  var pageText = ""
  guard let blocks = page["blocks"] as? [[String: Any]] else { continue }
  for block in blocks {
    var blockText = ""
    guard let paragraphs = block["paragraphs"] as? [[String: Any]] else { continue }
    for paragraph in paragraphs {
      var paragraphText = ""
      guard let words = paragraph["words"] as? [[String: Any]] else { continue }
      for word in words {
        var wordText = ""
        guard let symbols = word["symbols"] as? [[String: Any]] else { continue }
        for symbol in symbols {
          let text = symbol["text"] as? String ?? ""
          let confidence = symbol["confidence"] as? Float ?? 0.0
          wordText += text
          print("Symbol text: \(text) (confidence: \(confidence)%n")
        }
        let confidence = word["confidence"] as? Float ?? 0.0
        print("Word text: \(wordText) (confidence: \(confidence)%n%n")
```