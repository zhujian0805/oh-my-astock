#!/usr/bin/env python3
"""
Logging configuration module for the stock evaluation system.
"""

import logging
import sys
from typing import Optional

def setup_logging(debug: bool = False) -> logging.Logger:
    """
    Set up logging configuration for the application.
    
    Args:
        debug (bool): Enable debug logging if True
        
    Returns:
        logging.Logger: Configured logger instance
    """
    # Determine log level
    log_level = logging.DEBUG if debug else logging.WARNING
    
    # Create logger
    logger = logging.getLogger('stock_evaluator')
    logger.setLevel(log_level)
    
    # Prevent duplicate handlers if function is called multiple times
    if logger.handlers:
        logger.handlers.clear()
    
    # Create console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    
    # Create formatter
    if debug:
        # More detailed format for debug mode
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s'
        )
    else:
        # Simpler format for normal operation
        formatter = logging.Formatter(
            '%(asctime)s - %(levelname)s - %(message)s'
        )
    
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    
    # Create file handler for errors (optional)
    try:
        error_handler = logging.FileHandler('stock_evaluator_errors.log')
        error_handler.setLevel(logging.ERROR)
        error_handler.setFormatter(formatter)
        logger.addHandler(error_handler)
    except (PermissionError, FileNotFoundError):
        # If we can't create the log file, just continue without it
        pass
    
    # Set log level for external libraries to reduce noise
    if not debug:
        logging.getLogger('akshare').setLevel(logging.WARNING)
        logging.getLogger('urllib3').setLevel(logging.WARNING)
        logging.getLogger('requests').setLevel(logging.WARNING)
        # Also set root logger to WARNING to suppress all INFO messages globally
        logging.getLogger().setLevel(logging.WARNING)
    
    logger.debug("Logging setup completed")
    return logger
