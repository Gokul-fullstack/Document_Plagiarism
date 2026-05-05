"""
Synonym Detection Module
=========================
Uses NLTK WordNet to detect synonyms for enhanced plagiarism detection.
Treats synonym substitutions as near-matches, catching paraphrased plagiarism.

Algorithm: For each word, query WordNet synsets and collect all lemma names.
Complexity: O(1) per cached lookup, O(s) per uncached lookup where s = number of synsets.
"""

import functools

# Attempt to import and initialize NLTK WordNet
_wordnet_available = False
try:
    import nltk
    from nltk.corpus import wordnet
    # Ensure WordNet data is downloaded
    try:
        wordnet.synsets('test')
        _wordnet_available = True
    except LookupError:
        try:
            nltk.download('wordnet', quiet=True)
            nltk.download('omw-1.4', quiet=True)
            wordnet.synsets('test')
            _wordnet_available = True
        except Exception:
            _wordnet_available = False
except ImportError:
    _wordnet_available = False


@functools.lru_cache(maxsize=10000)
def get_synonyms(word):
    """
    Get the set of synonyms for a word using WordNet.

    Uses LRU cache to avoid repeated lookups — after the first call,
    subsequent calls for the same word are O(1).

    Args:
        word (str): The word to find synonyms for (should be lowercase).

    Returns:
        frozenset: A frozenset of synonym strings (lowercase, underscores replaced).
    
    Time Complexity: O(s × l) where s = synsets, l = lemmas per synset (first call)
                     O(1) for cached calls
    """
    if not _wordnet_available:
        return frozenset({word})

    synonyms = set()
    synonyms.add(word)

    for synset in wordnet.synsets(word):
        for lemma in synset.lemmas():
            # WordNet lemmas may have underscores for multi-word expressions
            synonym = lemma.name().lower().replace('_', ' ')
            synonyms.add(synonym)

    return frozenset(synonyms)


def are_synonyms(word1, word2):
    """
    Check if two words are synonyms (direct WordNet synonyms).

    Args:
        word1 (str): First word (lowercase).
        word2 (str): Second word (lowercase).

    Returns:
        bool: True if the words share at least one synonym set.
    """
    if word1 == word2:
        return True
    return word2 in get_synonyms(word1)


def synonym_aware_shingle_similarity(shingle1_words, shingle2_words):
    """
    Compute similarity between two shingles (word tuples) accounting for synonyms.

    Each word position is compared; if the words are direct synonyms, 
    that position scores 1.0, otherwise 0.0. The final score is the 
    fraction of matching positions.

    Args:
        shingle1_words (tuple): Tuple of words from shingle 1.
        shingle2_words (tuple): Tuple of words from shingle 2.

    Returns:
        float: Similarity score between 0.0 and 1.0.
    
    Time Complexity: O(k × s) where k = shingle length, s = avg synonym lookup time
    """
    if len(shingle1_words) != len(shingle2_words):
        return 0.0

    matches = sum(1 for w1, w2 in zip(shingle1_words, shingle2_words)
                  if are_synonyms(w1, w2))
    return matches / len(shingle1_words)


def find_synonym_matches(words1, words2, k=5, min_similarity=0.8):
    """
    Find near-matching shingles between two word lists using synonym awareness.

    Slides a k-word window over both documents and checks for synonym-based
    similarity above the threshold.

    Args:
        words1 (list): Word list from document 1.
        words2 (list): Word list from document 2.
        k (int): Shingle size (number of words).
        min_similarity (float): Minimum synonym similarity to count as a match.

    Returns:
        list: List of dicts with keys:
            - 'words1': matched words from doc1
            - 'words2': matched words from doc2
            - 'pos1': word offset in doc1
            - 'pos2': word offset in doc2
            - 'similarity': synonym similarity score
    
    Time Complexity: O(n × m × k) where n, m = word counts, k = shingle size
                     (in practice much faster due to early termination and caching)
    """
    matches = []
    
    # Build shingles for doc2 with positions for lookup
    shingles2 = []
    for j in range(len(words2) - k + 1):
        shingles2.append((j, tuple(words2[j:j + k])))

    for i in range(len(words1) - k + 1):
        s1 = tuple(words1[i:i + k])
        for j, s2 in shingles2:
            sim = synonym_aware_shingle_similarity(s1, s2)
            if sim >= min_similarity:
                matches.append({
                    'words1': s1,
                    'words2': s2,
                    'pos1': i,
                    'pos2': j,
                    'similarity': sim
                })

    return matches


def is_available():
    """Check if WordNet synonym detection is available."""
    return _wordnet_available
