#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Sat Oct 24 17:52:34 2020

@author: Martín Carlos Araya <martinaraya@gmail.com>
"""

__version__ = '0.6.7'
__release__ = 20260225
__all__ = ['BFS', 'lean_BFS', 'DFS', 'hybrid_BFS', 'print_path']


from unyts import unyts_parameters_
from .Empty import Empty
from .helpers.logger import logger
from .helpers.timer import timeit
from .dictionaries import uncertain_names

from threading import Thread
from time import sleep

_uncertain_names = frozenset(uncertain_names)


def _is_uncertain(node) -> bool:
    """Return True if the node name is shared by units of different dimensions, like 'oz'."""
    return str(node) in _uncertain_names


def _crosses_uncertain(path, next_node) -> bool:
    """
    Return True if `next_node` would make the path go through an uncertain name.

    An uncertain name can be the start or the end of a path, but going through it would
    join units of different dimensions, like volume and weight through 'ounce'.
    """
    return _is_uncertain(path[-1]) and not _is_uncertain(next_node) and not all(map(_is_uncertain, path))

@timeit
def BFS(graph, start, end, verbose=False) -> list:
    """
    Implementation of Breadth-First Search algorithm.
    Assumes graph is a digraph; `start` and `end` are nodes in the graph network.
    Returns a shortest path from `start` to `end` in graph.

    Parameters
    ----------
    graph: Digraph
    start: node
    end: node
    verbose: bool
        to print or not print messages.
    Returns
    -------
    shortest_path: list
    """
    # track visited nodes rather than full paths to avoid exploding memory
    init_path = [start]
    path_queue = [init_path]
    visited_nodes = set()
    while path_queue:
        if not unyts_parameters_.is_intime():
            return Empty
        conv_path = path_queue.pop(0)
        last_node = conv_path[-1]
        if last_node in visited_nodes:
            if verbose:
                logger.info(f"<BFS>: skipping path to already visited node {last_node}")
            continue
        if verbose:
            logger.info(f"<BFS> {len(path_queue)} paths in queue. Current BFS path:\n{print_path(conv_path)}")
        visited_nodes.add(last_node)
        if last_node is end:
            if verbose:
                logger.info(f"<BFS> Found end node {end.get_name()} in the path:\n{print_path(conv_path)}")
            return conv_path
        path_queue += [conv_path + [next_node]
                       for next_node in graph.children_of(last_node)
                       if next_node not in conv_path and not _crosses_uncertain(conv_path, next_node)]

def DFS(graph, start, end, verbose=False, branch_depht=25) -> list:
    """
    Implementation of Depth-First Search algorithm.
    Assumes graph is a digraph; `start` and `end` are nodes in the graph network.
    Returns a first found path from `start` to `end` in graph.

    Parameters
    ----------
    graph: Digraph
    start: node
    end: node
    verbose: bool
        to print or not print messages.
    Returns
    -------
    shortest_path: list
    """
    from unyts.converter import _get_descendants
    branch_depht = unyts_parameters_.generations_limit() if branch_depht is None else branch_depht
    def dfs_(graph, node, visited, path_queue, trail):
        """Recursive function to perform DFS. The trail is the full path from `start` to `node`."""
        visited.add(node)
        for child in graph.children_of(node):
            if not unyts_parameters_.is_intime():
                path_queue.append(Empty)
                break
            this_path = []
            if child in visited or _crosses_uncertain(trail, child):
                continue
            if end.get_name() not in _get_descendants(child.get_name(), branch_depht):
                continue
            else:
                this_path.append(child)
                if child is end:
                    return path_queue + this_path
                else:
                    this_path = dfs_(graph, child, visited, this_path, trail + [child])
                    if end in this_path:
                        path_queue += this_path
                        break
        return path_queue
    path_queue = [start]
    visited = set()
    path_queue = dfs_(graph, start, visited, path_queue, [start])
    if end in path_queue:
        return path_queue
    if Empty in path_queue:
        return Empty


class SlimUDigraph(object):
    """
    A simplified class, from the UDgraph class, to store a slimmed digraph dictionary containing only units related to the start and end of the search.
    The `edges` attribute is a dict mapping each node to a list of its children.
    The `children_of` method returns the list of nodes with direct relation to the key node. This method will be used by the search algorithms.
    """
    def __init__(self, edges:dict={}):
        """Init method for SlimUDigraph class."""
        self.edges = edges

    def children_of(self, node):
        """Returns the list of nodes with direct relation to the key node. This method will be used by the search algorithms."""
        return self.edges[node][0] if node in self.edges else []

@timeit
def lean_BFS(graph, start, end, verbose=False, max_generations_screening=25) -> list:
    """
    Runs BFS algorithm on a lean digraph network, where only the nodes related to the `start` and `end` nodes are kept.
    Assumes graph is a digraph; `start` and `end` are nodes in the graph network.
    Returns a shortest path from `start` to `end` in graph.

    Parameters
    ----------
    graph: Digraph
    start: node
    end: node
    verbose: bool
        to print or not print messages.
    max_generations_screening: int
        maximum number of descendants generations, from the start and end unyts, that could be included in the slimmed network.
    Returns
    -------
    shortest_path: list
    """
    from unyts.converter import _get_descendants
    max_generations_screening = unyts_parameters_.generations_limit() if max_generations_screening is None else max_generations_screening
    generations_list = [g for g in [0, 1, 2, 3, 4, 5, 7, 10, 13, 16, 20, 25, 30, 40, 50] if g < max_generations_screening] + [max_generations_screening]
    selection, sizes = set(), None
    for generations in generations_list:
        generations += 1
        # a path can go only through nodes of the network, the combinations of units are not useful here
        start_descendants = _get_descendants(start.get_name(), generations, get_combinations=False)
        end_descendants = _get_descendants(end.get_name(), generations, get_combinations=False)
        selection = start_descendants.intersection(end_descendants)
        if len(selection) > 0:
            break
        if (len(start_descendants), len(end_descendants)) == sizes:
            # all the descendants were found already, so there is no path
            return None
        sizes = len(start_descendants), len(end_descendants)
    selection = selection.union({node for each in selection for node in _get_descendants(each, generations, get_combinations=False)})
    selected_edges = {k: v for k, v in graph.edges.items() if k.get_name() in selection}
    if len(selected_edges) > 0:
        if verbose:
            logger.debug(f"<lean BFS> search graph slimmed from {len(graph.edges)} to {len(selected_edges)} nodes, in {generations} generations.")
        slim_graph = SlimUDigraph(selected_edges)
        return BFS(slim_graph, start, end, verbose=verbose and unyts_parameters_.verbose_details_ > 0)

class SerialRun(object):
    """A class to run a function in serial, used when parallel processing is not enabled or available. The `start` method runs the target function and returns its result, while checking if another run has already finished and returned a result to avoid redundant computation."""
    def __init__(self, target, args):
        """Init method for SerialRun class."""
        self.target = target
        self.args = args
    def start(self):
        """Start the target function and return its result."""
        # check if other run has finished already
        for each in self.args[0].values():
            if each != '' and each is not None:
                return each
        try:
            return self.target(*self.args)
        except:
            return None

@timeit
def _bfs(results, graph, start, end, verbose=False):
    """Execute BFS and store result in results dict, None if the search fails."""
    try:
        results['bfs'] = BFS(graph, start, end, verbose=verbose)
    except Exception:
        logger.exception("BFS search failed.")
        results['bfs'] = None
    return results['bfs']

@timeit
def _lean_bfs(results, graph, start, end, verbose=False, max_generations_screening=25):
    """Execute lean_BFS and store result in results dict, None if the search fails."""
    try:
        results['lean_bfs'] = lean_BFS(graph, start, end, verbose=verbose,
                                       max_generations_screening=max_generations_screening)
    except Exception:
        logger.exception("lean_BFS search failed.")
        results['lean_bfs'] = None
    return results['lean_bfs']

@timeit
def hybrid_BFS(graph, start, end, verbose=False, max_generations_screening=25) -> list:
    """
    Runs lean_BFS and BFS searches in two independent threads, and returns the first obtained result.
    Returns a shortest path from `start` to `end` in graph.

    Parameters
    ----------
    graph: Digraph
    start: node
    end: node
    verbose: bool
        to print or not print messages.
    max_generations_screening: int
        maximum number of descendants generations, from the start and end unyts, that could be included in the slimmed network of the lean_BFS.
    Returns
    -------
    shortest_path: list
    """

    # threads are used also when multiprocessing is selected: other processes can't share
    # the results dictionary, and copying the network to them takes longer than the search.
    runner = Thread if unyts_parameters_.parallel_ else SerialRun

    verbose_ = verbose and unyts_parameters_.verbose_details_ > 0
    results_ = {'bfs': '', 'lean_bfs': ''}

    runner_lean_bfs = runner(target=_lean_bfs,
                             args=(results_, graph, start, end, verbose_, max_generations_screening))
    runner_bfs = runner(target=_bfs, args=(results_, graph, start, end, verbose_))
    if verbose:
        logger.info(f"<hybrid BFS> starting BFS and lean_BFS threads, from {start} to {end}")

    _ = runner_lean_bfs.start()
    _ = runner_bfs.start()

    _running = True
    while _running:
        if results_['lean_bfs'] != '' and results_['lean_bfs'] is not None:
            _running = False
            _return = results_['lean_bfs']
            if verbose:
                logger.info(f"<lean BFS> lean_BFS has found a path.")
        elif results_['bfs'] != '' and results_['bfs'] is not None:
            _running = False
            _return = results_['bfs']
            if verbose:
                logger.info(f"<lean BFS> BFS has found a path.")
        elif results_['bfs'] is None and results_['lean_bfs'] is None:
            _running = False
            _return = None
        elif runner is SerialRun:
            # both searches are over, nothing else to wait for
            _running = False
            _return = None
        elif not unyts_parameters_.is_intime():
            _running = False
            _return = Empty
        else:
            sleep(0.0005)

    return _return

@timeit
def print_path(path: list) -> str:
    """
    Assumes path is a list of nodes.

    Parameters
    ----------
    path: list
        a list of nodes
    Returns
    -------
    str
        string representation of list of nodes
    """
    result = '    '
    if len(path) == 1:
        result = f"{path[0]} = {path[0]}"
    else:
        for i in range(len(path)):
            if type(path[i]) is str and path[i] not in ['(1)', '(v)']:
                if result[-3:] == ' > ':
                    result = result[:-3]
                result = result + ' ' + path[i] + ' '
            elif type(path[i]) in (int, float, complex):
                result = f"{result}{path[i]} "
            else:
                result = f"{result}{path[i]}"
                if i != len(path) - 1:
                    result = f"{result} > "
    return result.strip()
