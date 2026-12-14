"""Configuration manager for stock evaluation."""

import os
import yaml
from datetime import date, timedelta
from typing import List, Dict, Any

class ConfigManager:
    """Class to manage configuration settings for stock evaluation."""
    
    def __init__(self, config_path: str = "config.yaml"):
        # Fall back to the shared config.yaml when the given relative path does not exist
        if not os.path.exists(config_path) and not os.path.isabs(config_path):
            shared = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), config_path)
            if os.path.exists(shared):
                config_path = shared
        self.config_path = config_path
        self.config = self._load_config()
    
    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from YAML file."""
        if not os.path.exists(self.config_path):
            return self._get_default_config()
        
        try:
            with open(self.config_path, 'r') as file:
                return yaml.safe_load(file) or self._get_default_config()
        except Exception as e:
            print(f"Warning: Could not load config file {self.config_path}: {e}")
            return self._get_default_config()
    
    def _get_default_config(self) -> Dict[str, Any]:
        """Get default configuration."""
        return {
            "strategies": {
                "include": "all",
                "exclude": []
            },
            "data": {
                "max_data_age": 3,
                "default_workers": 10
            },
            "cache": {
                "enabled": True,
                "directory": os.path.expanduser("~/.cache/stock"),
                "expiration_time": 86400  # 24 hours
            }
        }
    
    def get_date_ranges(self) -> List[Dict[str, str]]:
        """Create and return date range configurations."""
        today = date.today()
        return [
            {'start': (today - timedelta(days=180)).strftime('%Y-%m-%d'), 
             'end': today.strftime('%Y-%m-%d'), 
             'desc': 'Past 180 days'},
            {'start': (today - timedelta(days=90)).strftime('%Y-%m-%d'), 
             'end': today.strftime('%Y-%m-%d'), 
             'desc': 'Past 90 days'},
            {'start': (today - timedelta(days=30)).strftime('%Y-%m-%d'), 
             'end': today.strftime('%Y-%m-%d'), 
             'desc': 'Past 30 days'},
        ]
    
    def filter_stocks(self, stocks: List[str], pattern: str) -> List[str]:
        """
        Filter stock codes based on patterns.
        Supports comma-separated patterns, pipe-separated patterns, or single patterns.
        """
        # Skip filtering if pattern is empty
        if not pattern:
            return stocks
        
        # Detect and split the pattern based on separators
        patterns = []
        if ',' in pattern:
            patterns = [p.strip() for p in pattern.split(',') if p.strip()]
        elif '|' in pattern:
            patterns = [p.strip() for p in pattern.split('|') if p.strip()]
        else:
            # Single pattern
            patterns = [pattern.strip()]
        
        # Filter stock codes based on patterns
        filtered_codes = []
        for code in stocks:
            for p in patterns:
                if p in code:
                    filtered_codes.append(code)
                    break
        
        return filtered_codes
    
    def determine_workers(self, requested_workers: int = None) -> int:
        """Determine appropriate number of worker threads."""
        if requested_workers:
            return requested_workers
        default_workers = self.config.get("data", {}).get("default_workers", 10)
        return min(default_workers, os.cpu_count() or 4, 8)
    
    def get_strategy_config(self) -> Dict[str, Any]:
        """Get strategy configuration."""
        return self.config.get("strategies", {"include": "all", "exclude": []})
    
    def get_data_config(self) -> Dict[str, Any]:
        """Get data configuration."""
        return self.config.get("data", {"max_data_age": 3, "default_workers": 10})
    
    def get_cache_config(self) -> Dict[str, Any]:
        """Get cache configuration."""
        cache_config = self.config.get("cache", {
            "enabled": True,
            "directory": os.path.expanduser("~/.cache/stock"),
            "expiration_time": 86400
        })

        # Ensure directory path is expanded
        if "directory" in cache_config:
            cache_config["directory"] = os.path.expanduser(cache_config["directory"])

        return cache_config