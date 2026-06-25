import sqlite3
import os
from config import *
from models import SceNetAdhocctlProductCode

class DatabaseManager:
    def __init__(self):
        self.conn = None
    
    def initialize_database(self):
        """Initialize SQLite database with required tables"""
        try:
            # FIX: check_same_thread=False agar aman jika dipanggil dari thread berbeda
            self.conn = sqlite3.connect(SERVER_DATABASE, check_same_thread=False)
            
            # FIX: WAL mode = write tidak block read, jauh lebih baik untuk server
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
            
            cursor = self.conn.cursor()
            
            # Create product IDs table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS productids (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL
                )
            ''')
            
            # Create crosslinks table for region linking
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS crosslinks (
                    id_from TEXT PRIMARY KEY,
                    id_to TEXT NOT NULL
                )
            ''')
            
            self.conn.commit()
            return True
            
        except Exception as e:
            print(f"Database initialization error: {e}")
            return False
    
    def game_product_override(self, product: SceNetAdhocctlProductCode):
        """Apply game product cross-linking"""
        if not self.conn:
            if not self.initialize_database():
                return
        
        product_str = str(product)
        
        try:
            cursor = self.conn.cursor()
            
            cursor.execute("SELECT id_to FROM crosslinks WHERE id_from=?", (product_str,))
            result = cursor.fetchone()
            
            if result:
                crosslink_id = result[0]
                product.data = crosslink_id.encode('ascii')[:PRODUCT_CODE_LENGTH]
                print(f"Crosslinked {product_str} to {crosslink_id}")
                return
            
            cursor.execute("SELECT * FROM productids WHERE id=?", (product_str,))
            result = cursor.fetchone()
            
            if not result:
                cursor.execute(
                    "INSERT INTO productids (id, name) VALUES (?, ?)",
                    (product_str, product_str)
                )
                self.conn.commit()
                print(f"Added unknown Product ID {product_str} to Database")
                
        except Exception as e:
            print(f"Database error in game_product_override: {e}")
    
    def get_game_name(self, product_id: str) -> str:
        """Get game display name from database"""
        if not self.conn:
            if not self.initialize_database():
                return product_id
        
        try:
            cursor = self.conn.cursor()
            cursor.execute("SELECT name FROM productids WHERE id=?", (product_id,))
            result = cursor.fetchone()
            return result[0] if result else product_id
                
        except Exception as e:
            print(f"Database error in get_game_name: {e}")
            return product_id
    
    def close(self):
        """Close database connection"""
        if self.conn:
            self.conn.close()
            self.conn = None
