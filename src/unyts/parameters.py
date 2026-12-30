#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Sat Oct 24 18:24:20 2020

@author: Martín Carlos Araya <martinaraya@gmail.com>
"""

__version__ = '0.6.13'
__release__ = 20260225
__all__ = ['unyts_parameters_', 'print_path', 'reload', 'raise_error', 'cache', 'set_density', 'get_density',
           'recursion_limit', 'verbose', 'set_algorithm', 'set_engine', 'get_engine', 'cpp_available',
           'set_max_combinations', 'get_max_combinations',
           'set_parallel', 'reset_default_parameters']

import os.path
from json import load as json_load, dump as json_dump
from os.path import isfile, isdir
from pathlib import Path
from sys import getrecursionlimit
from time import time
from math import isfinite
from .helpers.logger import logger

ini_path = Path(__file__).with_name('parameters.ini').absolute()
ini_backup = Path(__file__).with_name('parameters.backup').absolute()
dir_path = os.path.dirname(ini_path) + '/'
off_switches = ('false', 'off', 'no', 'none', 'null', 'not', '')
__max_recursion_default__ = 12
__max_generations_default__ = 25
__max_combinations_default__ = 50000
__timeout__ = 30
__default_density__ = 0.997
__default_fvf__ = 1.0
__default_logger_level__ = "INFO"


def _default_params() -> dict:
    """Return the default persisted parameters for unyts."""
    return {
        'print_path': False,
        'cache': True,
        'reload': True,
        'raise_error': True,
        'verbose': False,
        'verbose_details': 0,
        'reduce_parentheses': True,
        'show_version': False,
        'density': __default_density__,
        'fvf': __default_fvf__,
        'max_recursion': __max_recursion_default__,
        'algorithm': 'lean_BFS',
        'engine': 'python',
        'max_generations': __max_generations_default__,
        'max_combinations': __max_combinations_default__,
        'timeout': __timeout__,
        'parallel': False,
        'config_files_folder': None,
        'timing': False,
        'testing': False,
        'logger_level': __default_logger_level__,
    }

class UnytsParameters(object):
    """
    class to load the user preferences
    """

    def __init__(self, reload=None) -> None:
        """Init the UnytsParameters object, loading preferences from the ini file or using defaults."""
        self.config_files_folder_ = dir_path
        self.print_path_ = False
        self.cache_ = True
        self.raise_error_ = True
        self.verbose_ = False
        self.verbose_details_ = 0
        self.reduce_parentheses_ = True
        self.show_version_ = True
        self.density_ = __default_density__  # g/cm3
        self.fvf_ = __default_fvf__  # res_vol/std_vol
        self.max_recursion_ = __max_recursion_default__
        self.algorithm_ = 'lean_BFS'
        self.engine_ = 'python'
        self.max_generations_ = __max_generations_default__
        self.max_combinations_ = __max_combinations_default__
        self.timeout_ = __timeout__
        self._timing = False
        self._testing = False
        self._write_failed = False
        self.load_params()
        self.reload_ = self.reload_ if reload is None else bool(reload)
        self.memory_ = not self.reload_
        self.last_path_str = ""
        self.gui = False
        self.threading_ = self.threading_available()
        self.multiprocessing_ = self.multiprocessing_available()
        self.parallel_ = (self.threading_ or self.multiprocessing_) and self.parallel_
        self._deactivate_parallel = True  # to hide the Parallel menu in the GUI
        self._warnings = []
        self._start_time = 0

    def threading_available(self):
        """Return whether threading is available."""
        try:
            import threading
            threading_ = True
        except ModuleNotFoundError:
            threading_ = False
        return threading_

    def multiprocessing_available(self):
        """Return whether multiprocessing is available."""
        try:
            import multiprocessing
            multiprocessing_ = True
        except ModuleNotFoundError:
            multiprocessing_ = False
        return multiprocessing_

    def load_params(self) -> None:
        """Load parameters from the ini file or use defaults."""
        if isfile(ini_path):
            with open(ini_path, 'r') as f:
                params = json_load(f)
        else:
            params = _default_params()
            self._write_params(params, ini_path)
        self.print_path_ = params['print_path'] if 'print_path' in params else False
        self.cache_ = params['cache'] if 'cache' in params else True
        self.reload_ = params['reload'] if 'reload' in params else False
        self.raise_error_ = params['raise_error'] if 'raise_error' in params else True
        self.verbose_ = params['verbose'] if 'verbose' in params else False
        self.verbose_details_ = params['verbose_details'] if 'verbose_details' in params else 0
        self.reduce_parentheses_ = params['reduce_parentheses'] if 'reduce_parentheses' in params else True
        self.show_version_ = params['show_version'] if 'show_version' in params else True
        self.density_ = params['density'] if 'density' in params else __default_density__  # g/cm3
        self.fvf_ = params['fvf'] if 'fvf' in params else __default_fvf__
        self.max_recursion_ = params['max_recursion'] if 'max_recursion' in params else __max_recursion_default__
        self.algorithm_ = params['algorithm'] if 'algorithm' in params else 'BFS'
        self.engine_ = params['engine'] if params.get('engine') in ('python', 'cpp') else 'python'
        self.max_generations_ = params['max_generations'] if 'max_generations' in params else __max_generations_default__
        self.max_combinations_ = params['max_combinations'] if 'max_combinations' in params else __max_combinations_default__
        self.timeout_ = params['timeout'] if 'timeout' in params else __timeout__
        self.parallel_ = params['parallel'] if 'parallel' in params else False
        self.config_files_folder_ = dir_path if ('config_files_folder' not in params or params['config_files_folder'] is None) \
            else params['config_files_folder'] if ('config_files_folder' in params and isdir(params['config_files_folder'])) \
            else self.config_files_folder_
        self._timing = params['timing'] if 'timing' in params else False
        self._testing = params['testing'] if 'testing' in params else False

        if self.show_version_ and isfile(ini_backup):
            with open(ini_backup, 'r') as f:
                params = json_load(f)
            logger.info("Restoring configuration from previous installation...")
            self.print_path_ = params['print_path'] if 'print_path' in params else False
            self.cache_ = params['cache'] if 'cache' in params else True
            self.raise_error_ = params['raise_error'] if 'raise_error' in params else True
            self.verbose_ = params['verbose'] if 'verbose' in params else False
            self.verbose_details_ = params['verbose_details'] if 'verbose_details' in params else 0
            self.reduce_parentheses_ = params['reduce_parentheses'] if 'reduce_parentheses' in params else True
            self.density_ = params['density'] if 'density' in params else __default_density__  # g/cm3
            self.fvf_ = params['fvf'] if 'fvf' in params else __default_fvf__
            self.max_recursion_ = params['max_recursion'] if 'max_recursion' in params else __max_recursion_default__
            self.algorithm_ = params['algorithm'] if 'algorithm' in params else 'BFS'
            self.engine_ = params['engine'] if params.get('engine') in ('python', 'cpp') else 'python'
            self.max_generations_ = params['max_generations'] if 'max_generations' in params else __max_generations_default__
            self.max_combinations_ = params['max_combinations'] if 'max_combinations' in params else __max_combinations_default__
            self.timeout_ = params['timeout'] if 'timeout' in params else __timeout__
            self.parallel_ = params['parallel'] if 'parallel' in params else True
            self.config_files_folder_ = dir_path if ('config_files_folder' not in params or params['config_files_folder'] is None) \
                else params['config_files_folder'] if ('config_files_folder' in params and isdir(params['config_files_folder'])) \
                else self.config_files_folder_
            self._timing = params['timing'] if 'timing' in params else False
            self._testing = params['testing'] if 'testing' in params else False

    def save_params(self) -> None:
        """Save the current parameters to the ini file."""
        params = {'print_path': self.print_path_,
                  'cache': self.cache_,
                  'reload': self.reload_,
                  'raise_error': self.raise_error_,
                  'verbose': self.verbose_,
                  'verbose_details': self.verbose_details_,
                  'reduce_parentheses': self.reduce_parentheses_,
                  'show_version': self.show_version_,
                  'density': self.density_,
                  'fvf': self.fvf_,
                  'max_recursion': self.max_recursion_,
                  'algorithm': self.algorithm_,
                  'engine': self.engine_,
                  'max_generations': self.max_generations_,
                  'max_combinations': self.max_combinations_,
                  'timeout': self.timeout_,
                  'parallel': self.parallel_,
                  'config_files_folder': self.config_files_folder_ if self.config_files_folder_ != dir_path else None,
                  'timing': self._timing,
                  'testing': self._testing,
                  'logger_level': logger.get_current_level()}
        self._write_params(params, ini_path, ini_backup)

    def _write_params(self, params: dict, *paths) -> None:
        """
        Write the parameters to the provided files.
        If the files can't be written, like in a read-only installation, the parameters are
        kept only for the current session.
        """
        try:
            for path in paths:
                with open(path, 'w') as f:
                    json_dump(params, f)
        except OSError as e:
            if not self._write_failed:
                logger.warning(f"Not able to save the parameters, changes will be lost at the end of this session: {e}")
            self._write_failed = True

    def is_cache_current(self) -> bool:
        """Return whether the cache files were written by this version of unyts."""
        from . import __version__ as unyts_version
        try:
            with open(self.get_user_folder() + 'cache_version.cache', 'r') as f:
                return json_load(f) == unyts_version
        except (OSError, ValueError):
            return False

    def save_cache_version(self) -> None:
        """Write the version of unyts that created the cache files."""
        from . import __version__ as unyts_version
        try:
            with open(self.get_user_folder() + 'cache_version.cache', 'w') as f:
                json_dump(unyts_version, f)
        except OSError as e:
            logger.warning(f"Not able to save the cache files: {e}")

    def print_path(self, switch=None) -> None:
        """Toggle or set the print path parameter."""
        _prev = self.print_path_
        if switch is None:
            self.print_path_ = not self.print_path_
        elif type(switch) is str:
            if switch.lower().strip() in off_switches:
                self.print_path_ = False
            else:
                self.print_path_ = True
        else:
            self.print_path_ = bool(switch)
        if _prev != self.print_path_:
            logger.info(f"print path {'ON' if self.print_path_ else 'OFF'}")
        self.save_params()

    def cache(self, switch=None) -> None:
        """Toggle or set the cache parameter."""
        if switch is None:
            self.cache_ = not self.cache_
        elif type(switch) is str:
            if switch.lower().strip() in off_switches:
                self.cache_ = False
            else:
                self.cache_ = True
        else:
            self.cache_ = bool(switch)
        logger.info(f"cache {'ON' if self.cache_ else 'OFF'}")
        self.save_params()

    def raise_error(self, switch=None) -> None:
        """Toggle or set the raise_error parameter."""
        if switch is None:
            self.raise_error_ = not self.raise_error_
        elif type(switch) is str:
            if switch.lower().strip() in off_switches:
                self.raise_error_ = False
            else:
                self.raise_error_ = True
        else:
            self.raise_error_ = bool(switch)
        logger.info(f"raise_error {'ON' if self.raise_error_ else 'OFF'}")
        self.save_params()

    def verbose(self, switch=None) -> None:
        """Toggle or set the verbose parameter."""
        _prev = self.verbose_
        if type(switch) is int:
            self.verbose_details_ = switch
            if switch <= 0:
                switch = False
            else:  # switch >= 1:
                switch = True
        if switch is None:
            self.verbose_ = not self.verbose_
        elif type(switch) is str:
            if switch.lower().strip() in off_switches:
                self.verbose_ = False
            else:
                self.verbose_ = True
        else:
            self.verbose_ = bool(switch)
        if _prev != self.verbose_:
            logger.info(f"verbose {'ON' if self.verbose_ else 'OFF'}")
        self.save_params()

    @property
    def logger_level(self) -> str:
        """Return the current logger level."""
        return logger.get_current_level()

    def set_logger_level(self, level:str="INFO") -> None:
        """Set the logger level."""
        if type(level) is str and level.upper() in ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]:
            logger.set_level(level)
            self.save_params()

    def reload_next_time(self, switch=None):
        """Flag whether to reload the network and dictionary on next import."""
        if switch is None:
            self.reload_ = not self.reload_
        elif type(switch) is str:
            if switch.lower().strip() in off_switches:
                self.reload_ = False
            else:
                self.reload_ = True
        else:
            self.reload_ = bool(switch)
        if self.reload_:
            logger.info("Unyts will recreate dictionaries next time.")
        else:
            logger.info("Unyts will try to load dictionaries from cache next time.")
        self.save_params()

    def recursion_limit(self, limit=None):
        """Set or return the recursion limit."""
        if limit is None:
            return self.max_recursion_
        elif (type(limit) is str and limit.lower() == 'max') or limit is False:
            self.max_recursion_ = getrecursionlimit() - 15
        elif limit is True:
            self.max_recursion_ = __max_recursion_default__
        elif type(limit) is int:
            self.max_recursion_ = min(limit, getrecursionlimit() - 15)
        else:
            raise ValueError(f"not valid recursion limit, must be an integer or boolean.")
        self.save_params()
        return self.max_recursion_

    def generations_limit(self, limit=None):
        """Set or return the generations limit."""
        if limit is None:
            return self.max_generations_
        elif (type(limit) is str and limit.lower() == 'max') or limit is False:
            self.max_generations_ = __max_generations_default__
        elif limit is True:
            self.max_generations_ = __max_generations_default__
        elif type(limit) is int:
            self.max_generations_ = limit
        else:
            raise ValueError(f"not valid generations limit, must be an integer or boolean.")
        self.save_params()
        return self.max_generations_

    def get_max_combinations(self):
        """Return the maximum number of preloaded unit combinations."""
        return self.max_combinations_

    def set_max_combinations(self, max_combinations):
        """Set the maximum number of preloaded unit combinations (a positive integer or ``'unlimited'``)."""
        if isinstance(max_combinations, str) and max_combinations.lower() == 'unlimited':
            max_combinations = float('inf')
        elif isinstance(max_combinations, bool) or not isinstance(max_combinations, int) or max_combinations < 1:
            raise ValueError("max_combinations must be a positive integer or 'unlimited'.")
        self.max_combinations_ = max_combinations
        self.save_params()
        return self.max_combinations_

    def get_algorithm(self):
        """Return the current search algorithm."""
        return self.algorithm_

    def get_engine(self):
        """Return the current conversion engine."""
        return self.engine_

    def set_engine(self, engine: str):
        """Set the conversion engine to ``'python'`` or ``'cpp'``."""
        if engine not in ('python', 'cpp'):
            raise ValueError(f"valid engines are 'python' and 'cpp' not {engine!r}.")
        if engine == 'cpp' and not cpp_available():
            raise ImportError("C++ engine is not available; install a compatible unyts_cpp_native extension.")
        self.engine_ = engine
        if self.verbose_:
            logger.info(f"{engine} set as conversion engine.")
        self.save_params()

    def set_algorithm(self, algorithm:str):
        """Set the search algorithm."""
        if algorithm not in ['BFS', 'lean_BFS', 'DFS', 'hybrid_BFS']:
            logger.error(f"Valid algorithms are 'BFS', 'lean_BFS', 'hybrid_BFS', and 'DFS' not '{algorithm}'.")
        elif algorithm == 'hybrid_BFS' and not self.threading_:
            logger.critical("threading module not available in this Python installation.")
            if self.get_algorithm() == 'hybrid_BFS':
                _ = set_algorithm('lean_BFS')
            else:
                logger.info(f"keeping {self.get_algorithm()} as search algorithm.")
        else:
            self.algorithm_ = algorithm
            if self.verbose_:
                logger.info(f"{algorithm} set as search algorithm.")
                msg = "The search memory must be cleansed if intended to repeat searches with a different algorithm."
                if msg not in self._warnings:
                    logger.warning(msg)
                    self._warnings.append(msg)
            self.save_params()

    def set_parallel(self, method:str):
        """Set the parallel processing method."""
        if method is None:
            self.parallel_ = True
            self.threading_ = self.threading_available()
            self.multiprocessing_ = self.multiprocessing_available()
        elif type(method) is bool:
            self.parallel_ = method
            self.threading_ = self.threading_available()
            self.multiprocessing_ = self.multiprocessing_available()
        elif type(method) is str and len(method.strip()) > 0:
            if method.lower().strip()[0] == 't':
                self.parallel_ = True
                self.threading_ = True
                self.multiprocessing_ = False
            elif method.lower().strip()[0] in 'mp':
                self.parallel_ = True
                self.threading_ = False
                self.multiprocessing_ = True
            else:
                self.parallel_ = False
                self.threading_ = self.threading_available()
                self.multiprocessing_ = self.multiprocessing_available()
        else:
            raise ValueError(f"method argument should be set to 'threading' of 'multiprocessing', False to deactivate, or None for automatic detection.")
        msg = f"Parallel processing {'activated' if self.parallel_ else 'deactivated'}{', using ' if self.parallel_ else ''}{('multiprocessing' if self.multiprocessing_ else 'threading' if self.threading_ else '') if self.parallel_ else ''}."
        logger.info(msg)

    def get_parallel(self):
        """Return the current parallel processing setting."""
        return self.parallel_

    def set_timeout(self, timeout:int=120):
        """Set the timeout for path searches in seconds. Use -1 or False for no timeout, and 'max' or True for a very long timeout."""
        if type(timeout) is not int:
            raise TypeError("´timeout´ must be entered in seconds, as integer")
        self.timeout_ = timeout
        if timeout > 0:
            logger.info(f"path searches limited to {timeout} seconds.")
        else:
            logger.warning(f"path searches may run for unlimited time.")
        self.save_params()

    def get_timeout(self):
        """Return the current timeout value in seconds."""
        return self.timeout_

    def is_intime(self):
        """Return whether the current search is within the timeout limit."""
        if self._start_time == 0:
            self._start_time = time()
            return True
        elif self.timeout_ <= 0 or time() - self._start_time <= self.timeout_:  # not positive means no limit
            return True
        else:
            return False

    def reset_start_time(self):
        """Reset the start time for timeout checking."""
        self._start_time = 0

    def reset_default_parameters(self) -> None:
        """Reset user-tunable parameters to their package defaults."""
        defaults = _default_params()
        self.print_path_ = defaults['print_path']
        self.cache_ = defaults['cache']
        self.reload_ = defaults['reload']
        self.raise_error_ = defaults['raise_error']
        self.verbose_ = defaults['verbose']
        self.verbose_details_ = defaults['verbose_details']
        self.reduce_parentheses_ = defaults['reduce_parentheses']
        self.show_version_ = defaults['show_version']
        self.density_ = defaults['density']
        self.fvf_ = defaults['fvf']
        self.max_recursion_ = defaults['max_recursion']
        self.algorithm_ = defaults['algorithm']
        self.engine_ = defaults['engine']
        self.max_generations_ = defaults['max_generations']
        self.max_combinations_ = defaults['max_combinations']
        self.timeout_ = defaults['timeout']
        self.parallel_ = defaults['parallel']
        self._timing = defaults['timing']
        self._testing = defaults['testing']
        self._warnings = []
        self.reset_start_time()
        logger.set_level(defaults['logger_level'])
        self.save_params()
        logger.info("Parameters reset to default values.")

    def set_user_folder(self, path=None):
        """Define the folder where the configuration files are stored. If path is None, it will be set to the default folder."""
        if path is None:
            self.config_files_folder_ = dir_path
        elif isdir(path):
            # Keep the full directory path and ensure exactly one trailing separator.
            self.config_files_folder_ = os.path.join(str(Path(path)), '')
        else:
            logger.warning(f"Folder {path} doesn't exists, user folder not changed.")

    def get_user_folder(self):
        """Return the current user folder path."""
        return self.config_files_folder_


unyts_parameters_ = UnytsParameters()


def print_path(switch=None) -> None:
    """Set or return whether to print the path of each search."""
    unyts_parameters_.print_path(switch)


def raise_error(switch=None) -> None:
    """Set or return whether to raise an error on search failure."""
    unyts_parameters_.raise_error(switch)


def verbose(switch=None) -> None:
    """Set or return the verbosity level."""
    unyts_parameters_.verbose(switch)


def cache(switch=None) -> None:
    """Set or return whether to cache search results."""

    unyts_parameters_.cache(switch)

def recursion_limit(limit=None) -> int:
    """Set or return the recursion limit."""
    return unyts_parameters_.recursion_limit(limit)


def _density_value(density, units: str = 'g/cm3') -> float:
    """
    Return the density in g/cm3, after checking that it is valid.
    The density can be a number, a Density unit or a string like '850 kg/m3'.
    """
    from .units.ratios import Density
    if not isinstance(density, (int, float)) and not type(density) is Density:
        if isinstance(density, str) and ((',' in density and len(density.split(',')) == 2)
                                         or (' ' in density and len(density.split()) == 2)):
            density, units = density.strip('()').replace(',', ' ').split()
            try:
                density = float(density)
            except ValueError:
                raise ValueError("'density' must be a float or int.")
            return _density_value(density, units)
        raise ValueError("'density' must be a float or int.")
    elif type(density) is Density:
        density = density.to('g/cm3')
        density, units = density.value, density.unit
    if units.lower() not in ('g/cc', 'g/cm3', 'g/cm³'):
        from .converter import convert
        from .errors import NoConversionFoundError
        try:
            density = convert(density, units, 'g/cm3')
        except NoConversionFoundError:
            raise ValueError("density 'units' are not valid.")
        if density is None:
            raise ValueError("density 'units' are not valid.")
    if not isfinite(float(density)) or float(density) <= 0:
        raise ValueError("'density' must be a positive finite number.")
    return density


def set_density(density: float = None, units: str = 'g/cm3') -> None:
    """Set the density value and units."""
    if density is None:
        print('Please enter density g/cm³ or enter a tuple density, units like: 997, kg/m³ :')
        while density is None:
            density = input(' density (g/cm³) = ')
            if ',' in density and len(density.split(',')) == 2:
                density, units = density.strip('()').split(',')
                density, units = float(density), units.strip(' ()')
            elif ',' not in density:
                try:
                    density = float(density)
                except:
                    density = None
            else:
                density = None
    density = _density_value(density, units)
    unyts_parameters_.density_ = density
    logger.info(f"density set to {density} g/cm³")
    unyts_parameters_.save_params()


def _get_density() -> float:
    """Return the current density value."""
    while unyts_parameters_.density_ is None:
        density = input("Please set density value: ")
        try:
            density = float(density)
            unyts_parameters_.density_ = density
        except ValueError:
            print("'density' must be float or int.")
            density = None
    return unyts_parameters_.density_


def get_density():
    """Return the current density as a Density object in g/cm³."""
    from .units.ratios import Density
    if unyts_parameters_.density_ is None:
        raise ValueError("'density' is not set.")
    return Density(unyts_parameters_.density_, 'g/cc')


def reload() -> None:
    """Set the reload parameter to True, which will cause the network and dictionary to be re-created on next import. This is useful if you have made changes to the code and want to ensure that the latest version is used, or if you want to clear the cache and start fresh. Note that you may need to restart the Python kernel for the changes to take effect."""
    unyts_parameters_.reload_ = True
    unyts_parameters_.save_params()
    logger.info("On next 'import unyts', the dictionary and network will be re-created.\n It might be required to restart the Python kernel.")


def set_algorithm(algorithm:str):
    """Set the algorithm to be used for path searches."""
    if algorithm not in ['BFS', 'lean_BFS', 'DFS', 'hybrid_BFS']:
        raise ValueError(f"valid algorithms are 'BFS', 'lean_BFS', 'hybrid_BFS', and 'DFS' not {algorithm}.")
    unyts_parameters_.set_algorithm(algorithm)


def get_algorithm():
    """Return the current algorithm being used for path searches."""
    return unyts_parameters_.algorithm_


def cpp_available() -> bool:
    """Return whether the optional C++ conversion engine can be imported."""
    try:
        from importlib import import_module
        native = import_module('unyts_cpp_native')
    except ImportError:
        return False
    return all(hasattr(native, name) for name in (
        'convert', 'convertible', 'set_timeout', 'global_graph'))


def set_engine(engine: str):
    """Set the conversion engine to ``'python'`` or ``'cpp'``."""
    unyts_parameters_.set_engine(engine)


def get_engine():
    """Return the current conversion engine."""
    return unyts_parameters_.get_engine()


def set_parallel(method:str):
    """Set the parallel method to be used for path searches."""
    unyts_parameters_.set_parallel(method)


def get_parallel():
    """Return the current parallel method being used for path searches."""
    return unyts_parameters_.get_parallel()


def set_timeout(timeout:int=None):
    """Set the timeout for path searches in seconds. Use -1 or False for no timeout, and 'max' or True for a very long timeout."""
    if timeout is None:
        timeout = __timeout__
    if timeout is False:
        timeout = -1
    elif timeout is True:
        timeout = __timeout__
    if type(timeout) is not int:
        raise TypeError("´timeout´ must be entered in seconds, as integer")
    return unyts_parameters_.set_timeout(timeout)


def get_timeout():
    """Return the current timeout value in seconds."""
    return unyts_parameters_.get_timeout()


def set_logging_level(level:str="WARNING"):
    """Set the logging level."""
    unyts_parameters_.set_logger_level(level)


def reset_default_parameters() -> None:
    """Reset user-tunable parameters to their package defaults."""
    unyts_parameters_.reset_default_parameters()

def set_max_combinations(max_combinations):
    """Set the maximum number of combinations to be limited during database build."""
    return unyts_parameters_.set_max_combinations(max_combinations)

def get_max_combinations():
    """Return the current maximum number of combinations considered during database build."""
    return unyts_parameters_.get_max_combinations()
