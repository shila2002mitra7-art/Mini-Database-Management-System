"""
Table Formatter Module
Formats query results into readable tabular format.
"""

from typing import List, Any


class TableFormatter:
    """Formats query results as ASCII tables."""
    
    @staticmethod
    def format_table(columns: List[str], rows: List[List[Any]]) -> str:
        """
        Format data as an ASCII table.
        
        Args:
            columns: List of column names
            rows: List of data rows
            
        Returns:
            Formatted table string
        """
        if not columns:
            return ""
        
        # Convert all values to strings
        str_rows = [[str(val) for val in row] for row in rows]
        
        # Calculate column widths
        col_widths = [len(col) for col in columns]
        for row in str_rows:
            for i, val in enumerate(row):
                col_widths[i] = max(col_widths[i], len(val))
        
        # Build table
        lines = []
        
        # Top border
        lines.append(TableFormatter._build_border(col_widths))
        
        # Header
        header = "|"
        for col, width in zip(columns, col_widths):
            header += f" {col.ljust(width)} |"
        lines.append(header)
        
        # Header separator
        lines.append(TableFormatter._build_border(col_widths))
        
        # Data rows
        for row in str_rows:
            row_str = "|"
            for val, width in zip(row, col_widths):
                row_str += f" {val.ljust(width)} |"
            lines.append(row_str)
        
        # Bottom border
        lines.append(TableFormatter._build_border(col_widths))
        
        return "\n".join(lines)
    
    @staticmethod
    def _build_border(col_widths: List[int]) -> str:
        """Build a border line for the table."""
        border = "+"
        for width in col_widths:
            border += "-" * (width + 2) + "+"
        return border
