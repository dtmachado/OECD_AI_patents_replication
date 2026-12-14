import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import pytest
from matcher import LatinMatcher, CJKMatcher, load_english_terms

EN = LatinMatcher('english', load_english_terms())

@pytest.mark.parametrize('text,kw', [
    ('A method using Neural Networks for classification.', 'neural network'),
    ('Self-driving cars and obstacle-avoidance', 'self driving car'),
    ('Ant colony optimization of routes', 'ant colony optimisation'),
    ('a multi-head attention based transformer encoder', 'attention (…) transformer'),
    ('large language model transformer', 'language (…) transformer'),
    ('connectionist architecture', 'connectionis'),
    ('inductive logic programming system', 'inductive logic programm'),
    ('word embeddings are computed', 'embedding'),
    ('the speech-to-text engine', 'speech to text'),
    ('K-means clustering', 'K means'),
    ('naive Bayes classifier', 'naïve Bayes classifier'),
])
def test_en_hits(text, kw):
    assert kw in EN.match(text)

@pytest.mark.parametrize('text,kw', [
    ('an embedded system with a microcontroller', 'embedding'),
    ('a learning step. The transformer is a power transformer', 'learning (…) transformer'),
    ('a learning method to transform the signal', 'learning (…) transformer'),
    ('a network of neural cells', 'neural network'),
])
def test_en_misses(text, kw):
    assert kw not in EN.match(text)

def test_fr_de():
    fr = LatinMatcher('french', [('neural network', 'réseau de neurones'), ('machine learning', 'apprentissage automatique')])
    assert fr.match("Procédé utilisant des réseaux de neurones et l'apprentissage automatique") == {'neural network', 'machine learning'}
    de = LatinMatcher('german', [('image recognition', 'bilderkennung'), ('attention (…) transformer', 'aufmerksamkeit (…) transformer')])
    assert de.match('Verfahren zur Bilderkennung mit Aufmerksamkeit basiertem Transformer') == {'image recognition', 'attention (…) transformer'}

def test_cjk():
    m = CJKMatcher([('neural network', '神经网络'), ('deep learning', 'ディープ ラーニング'), ('attention (…) transformer', '注意力(…)transformer')])
    assert m.match('基于卷积神经 网络的方法') == {'neural network'}
    assert m.match('ディープラーニングを用いた') == {'deep learning'}
    assert m.match('基于多头注意力的Transformer模型') == {'attention (…) transformer'}
