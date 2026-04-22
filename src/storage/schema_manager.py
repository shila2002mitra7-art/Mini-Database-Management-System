"""
Schema Manager Module
Manages table schemas (catalog) and metadata.
"""

import json
import os
from typing import Dict, List, Any, Optional


class SchemaManager:
    """Manages database schemas and table metadata."""
    
    def __init__(self, schema_dir: str = "data/schemas"):
        """
        Initialize schema manager.
        
        Args:
            schema_dir: Directory to store schema files
        """
        self.schema_dir = schema_dir
        os.makedirs(schema_dir, exist_ok=True)
    
    def create_table(self, table_name: str, columns: List[Dict[str, str]]) -> None:
        """
        Create a new table schema.
        
        Args:
            table_name: Name of the table
            columns: List of column definitions with 'name' and 'type'
            
        Raises:
            ValueError: If table already exists or invalid schema
        """
        if self.table_exists(table_name):
            raise ValueError(f"Table '{table_name}' already exists")
        
        # Validate column names are unique
        col_names = [col['name'] for col in columns]
        if len(col_names) != len(set(col_names)):
            raise ValueError("Duplicate column names not allowed")
        
        schema = {
            'table_name': table_name,
            'columns': columns
        }
        
        schema_file = self._get_schema_file(table_name)
        with open(schema_file, 'w') as f:
            json.dump(schema, f, indent=2)
    
    def drop_table(self, table_name: str) -> None:
        """
        Drop a table schema.
        
        Args:
            table_name: Name of the table to drop
            
        Raises:
            ValueError: If table doesn't exist
        """
        if not self.table_exists(table_name):
            raise ValueError(f"Table '{table_name}' does not exist")
        
        schema_file = self._get_schema_file(table_name)
        os.remove(schema_file)
    
    def get_schema(self, table_name: str) -> Dict[str, Any]:
        """
        Get the schema for a table.
        
        Args:
            table_name: Name of the table
            
        Returns:
            Schema dictionary
            
        Raises:
            ValueError: If table doesn't exist
        """
        if not self.table_exists(table_name):
            raise ValueError(f"Table '{table_name}' does not exist")
        
        schema_file = self._get_schema_file(table_name)
        with open(schema_file, 'r') as f:
            return json.load(f)
    
    def table_exists(self, table_name: str) -> bool:
        """
        Check if a table exists.
        
        Args:
            table_name: Name of the table
            
        Returns:
            True if table exists, False otherwise
        """
        schema_file = self._get_schema_file(table_name)
        return os.path.exists(schema_file)
    
    def list_tables(self) -> List[str]:
        """
        List all tables in the database.
        
        Returns:
            List of table names
        """
        tables = []
        for filename in os.listdir(self.schema_dir):
            if filename.endswith('.json'):
                tables.append(filename[:-5])  # Remove .json extension
        return sorted(tables)
    
    def validate_columns(self, table_name: str, columns: List[str]) -> None:
        """
        Validate that columns exist in the table.
        
        Args:
            table_name: Name of the table
            columns: List of column names to validate
            
        Raises:
            ValueError: If any column doesn't exist
        """
        schema = self.get_schema(table_name)
        schema_columns = [col['name'] for col in schema['columns']]
        
        for col in columns:
            if col != '*' and col not in schema_columns:
                raise ValueError(f"Column '{col}' does not exist in table '{table_name}'")
    
    def validate_row(self, table_name: str, row: List[Any]) -> List[Any]:
        """
        Validate and type-cast a row of data.
        
        Args:
            table_name: Name of the table
            row: List of values
            
        Returns:
            Type-casted row
            
        Raises:
            ValueError: If row doesn't match schema
        """
        schema = self.get_schema(table_name)
        columns = schema['columns']
        
        if len(row) != len(columns):
            raise ValueError(
                f"Row has {len(row)} values but table has {len(columns)} columns"
            )
        
        validated_row = []
        for i, (value, col_def) in enumerate(zip(row, columns)):
            col_name = col_def['name']
            col_type = col_def['type']
            
            try:
                validated_value = self._cast_value(value, col_type)
                validated_row.append(validated_value)
            except (ValueError, TypeError) as e:
                raise ValueError(
                    f"Invalid value for column '{col_name}' (type {col_type}): {value}"
                )
        
        return validated_row
    
    def validate_update(self, table_name: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate and type-cast update values.
        
        Args:
            table_name: Name of the table
            updates: Dictionary of column: value pairs
            
        Returns:
            Type-casted updates dictionary
            
        Raises:
            ValueError: If updates don't match schema
        """
        schema = self.get_schema(table_name)
        columns = {col['name']: col['type'] for col in schema['columns']}
        
        validated_updates = {}
        for col_name, value in updates.items():
            if col_name not in columns:
                raise ValueError(f"Column '{col_name}' does not exist in table '{table_name}'")
            
            col_type = columns[col_name]
            try:
                validated_value = self._cast_value(value, col_type)
                validated_updates[col_name] = validated_value
            except (ValueError, TypeError):
                raise ValueError(
                    f"Invalid value for column '{col_name}' (type {col_type}): {value}"
                )
        
        return validated_updates
    
    def _cast_value(self, value: Any, col_type: str) -> Any:
        """
        Cast a value to the specified column type.
        
        Args:
            value: Value to cast
            col_type: Target type (INT, FLOAT, VARCHAR, BOOL)
            
        Returns:
            Casted value
            
        Raises:
            ValueError: If value cannot be cast to type
        """
        if col_type == 'INT':
            return int(value)
        elif col_type == 'FLOAT':
            return float(value)
        elif col_type == 'VARCHAR':
            return str(value)
        elif col_type == 'BOOL':
            if isinstance(value, bool):
                return value
            if isinstance(value, str):
                if value.upper() == 'TRUE':
                    return True
                elif value.upper() == 'FALSE':
                    return False
            raise ValueError(f"Cannot cast {value} to BOOL")
        else:
            raise ValueError(f"Unknown type: {col_type}")
    
    def _get_schema_file(self, table_name: str) -> str:
        """Get the file path for a table's schema."""
        return os.path.join(self.schema_dir, f"{table_name}.json")
