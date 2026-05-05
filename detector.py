"""
Plagiarism Detector — Core Algorithm Module
=============================================
Implements 5 DAA algorithms for document similarity detection:

1. k-Shingling        — Convert docs to sets of overlapping word sequences
2. MinHash            — Efficiently estimate Jaccard similarity
3. LSH (Locality Sensitive Hashing) — Fast candidate pair identification
4. Rabin-Karp         — Rolling hash for exact substring matching
5. TF-IDF + Cosine    — Weighted word-importance similarity

Each algorithm is documented with its time/space complexity.
"""

import hashlib
import random
import math
from collections import defaultdict

from parser import preprocess, get_lines_map
from synonym import find_synonym_matches, is_available as synonyms_available


# ==============================================================================
# Large prime for hash functions (Mersenne prime)
# ==============================================================================
_LARGE_PRIME = (1 << 61) - 1  # 2^61 - 1, a Mersenne prime
_HASH_RANGE = (1 << 32)       # 2^32, range for shingle hashes


class PlagiarismDetector:
    """
    Multi-algorithm plagiarism detector.

    Combines k-shingling, MinHash, LSH, Rabin-Karp, and TF-IDF cosine
    similarity to detect text overlaps between documents.

    Attributes:
        k (int): Shingle size (number of words per shingle).
        threshold (float): Minimum similarity score to flag a pair.
        num_hashes (int): Number of MinHash permutations.
        bands (int): Number of LSH bands.
        rows (int): Number of rows per LSH band.
        min_match_words (int): Minimum words for a Rabin-Karp match.
    """

    def __init__(self, k=5, threshold=0.3, num_hashes=100, bands=20, min_match_words=10):
        """
        Initialize the PlagiarismDetector.

        Args:
            k (int): Shingle size. Default 5 words.
            threshold (float): Similarity threshold (0.0 to 1.0). Default 0.3.
            num_hashes (int): Number of MinHash hash functions. Default 100.
            bands (int): Number of LSH bands. Default 20.
            min_match_words (int): Minimum word count for exact matches. Default 10.
        """
        self.k = k
        self.threshold = threshold
        self.num_hashes = num_hashes
        self.bands = bands
        self.rows = num_hashes // bands  # rows per band
        self.min_match_words = min_match_words

        # Pre-generate random hash function coefficients for MinHash
        # Each hash function: h(x) = (a * x + b) mod prime
        random.seed(42)  # Reproducible results
        self._hash_coeffs = [
            (random.randint(1, _LARGE_PRIME - 1), random.randint(0, _LARGE_PRIME - 1))
            for _ in range(num_hashes)
        ]

    # ==========================================================================
    # ALGORITHM 1: k-Shingling
    # ==========================================================================

    def shingle(self, text):
        """
        Convert text into a set of k-word shingles (hashed to integers).

        A shingle is a contiguous sequence of k words. Each shingle is hashed
        to a 32-bit integer for compact storage and fast comparison.

        Algorithm:
            1. Split text into words
            2. Slide a window of size k across the words
            3. Hash each k-word sequence to a 32-bit integer

        Args:
            text (str): Preprocessed text (lowercase, cleaned).

        Returns:
            set: Set of integer shingle hashes.

        Time Complexity: O(n * k) where n = number of words
                         (hashing each k-word shingle is O(k))
        Space Complexity: O(n) for storing the shingle set
        """
        words = text.split()
        if len(words) < self.k:
            # If document is shorter than k words, use the whole doc as one shingle
            h = hash(' '.join(words)) % _HASH_RANGE
            return {h}

        shingle_set = set()
        for i in range(len(words) - self.k + 1):
            # Join k consecutive words and hash them
            shingle_str = ' '.join(words[i:i + self.k])
            h = hash(shingle_str) % _HASH_RANGE
            shingle_set.add(h)

        return shingle_set

    def get_word_shingles(self, text):
        """
        Get shingles as word tuples (unhashed) for passage extraction.

        Args:
            text (str): Preprocessed text.

        Returns:
            list: List of (position, word_tuple) pairs.
        """
        words = text.split()
        shingles = []
        for i in range(len(words) - self.k + 1):
            shingles.append((i, tuple(words[i:i + self.k])))
        return shingles

    # ==========================================================================
    # ALGORITHM 2: MinHash
    # ==========================================================================

    def minhash_signature(self, shingle_set):
        """
        Compute the MinHash signature of a shingle set.

        MinHash approximates the Jaccard similarity between two sets.
        For each of `num_hashes` random hash functions, we record the
        minimum hash value across all shingles. Two documents' Jaccard
        similarity ≈ fraction of matching MinHash values.

        Algorithm:
            For each hash function h_i(x) = (a_i * x + b_i) mod prime:
                signature[i] = min(h_i(x) for x in shingle_set)

        Args:
            shingle_set (set): Set of integer shingle hashes.

        Returns:
            list: MinHash signature (list of `num_hashes` integers).

        Time Complexity: O(|S| * num_hashes) where |S| = shingle set size
        Space Complexity: O(num_hashes) for the signature
        """
        if not shingle_set:
            return [_LARGE_PRIME] * self.num_hashes

        signature = [float('inf')] * self.num_hashes

        for shingle_hash in shingle_set:
            for i, (a, b) in enumerate(self._hash_coeffs):
                # Apply hash function: h(x) = (a*x + b) mod prime
                h = (a * shingle_hash + b) % _LARGE_PRIME
                if h < signature[i]:
                    signature[i] = h

        return signature

    @staticmethod
    def minhash_similarity(sig1, sig2):
        """
        Estimate Jaccard similarity from two MinHash signatures.

        The estimate equals the fraction of positions where the 
        signatures agree.

        Args:
            sig1 (list): MinHash signature of document 1.
            sig2 (list): MinHash signature of document 2.

        Returns:
            float: Estimated Jaccard similarity (0.0 to 1.0).

        Time Complexity: O(num_hashes)
        """
        if len(sig1) != len(sig2):
            raise ValueError("Signatures must have the same length")
        matches = sum(1 for a, b in zip(sig1, sig2) if a == b)
        return matches / len(sig1)

    # ==========================================================================
    # ALGORITHM 3: Locality-Sensitive Hashing (LSH)
    # ==========================================================================

    def lsh_candidates(self, signatures_dict):
        """
        Find candidate similar pairs using Locality-Sensitive Hashing.

        The MinHash signature is divided into `bands` bands of `rows` rows.
        For each band, we hash the band portion of each signature into buckets.
        If two documents share a bucket in ANY band, they become a candidate pair.

        This avoids O(n²) full pairwise comparisons.

        Probability of two docs with Jaccard similarity s becoming candidates:
            P = 1 - (1 - s^rows)^bands
        With bands=20, rows=5: P(s=0.3) ≈ 0.96, P(s=0.1) ≈ 0.47

        Args:
            signatures_dict (dict): Mapping of doc_name → MinHash signature.

        Returns:
            set: Set of (doc_name1, doc_name2) candidate pairs (sorted tuples).

        Time Complexity: O(D * bands) where D = number of documents
        Space Complexity: O(D * bands) for the bucket tables
        """
        candidates = set()
        doc_names = list(signatures_dict.keys())

        for band_idx in range(self.bands):
            # Hash the band portion of each signature into buckets
            buckets = defaultdict(list)
            start = band_idx * self.rows
            end = start + self.rows

            for doc_name in doc_names:
                sig = signatures_dict[doc_name]
                # Create a hashable band key from the signature slice
                band = tuple(sig[start:end])
                band_hash = hash(band)
                buckets[band_hash].append(doc_name)

            # All documents in the same bucket become candidate pairs
            for bucket_docs in buckets.values():
                if len(bucket_docs) > 1:
                    for i in range(len(bucket_docs)):
                        for j in range(i + 1, len(bucket_docs)):
                            pair = tuple(sorted([bucket_docs[i], bucket_docs[j]]))
                            candidates.add(pair)

        return candidates

    # ==========================================================================
    # ALGORITHM 4: Rabin-Karp Rolling Hash
    # ==========================================================================

    def rabin_karp_match(self, text1, text2, min_len=None):
        """
        Find exact matching substrings between two texts using Rabin-Karp rolling hash.

        Uses a rolling polynomial hash to efficiently find matching word sequences
        of at least `min_len` words.

        Algorithm:
            1. Split both texts into words
            2. Build a hash table of all min_len-word sequences in text1
            3. Roll through text2, checking for hash matches
            4. Verify matches to eliminate hash collisions
            5. Extend matches to find the longest common substring at each position

        Args:
            text1 (str): Preprocessed text of document 1.
            text2 (str): Preprocessed text of document 2.
            min_len (int): Minimum number of words for a match. Default: self.min_match_words.

        Returns:
            list: List of dicts with keys:
                - 'text': The matching substring
                - 'pos1': Character offset in original text1
                - 'pos2': Character offset in original text2
                - 'word_pos1': Word offset in text1
                - 'word_pos2': Word offset in text2
                - 'length': Number of matching words

        Time Complexity: O(n + m) average case, O(n * m) worst case
                         where n, m = word counts of the two documents
        Space Complexity: O(n) for the hash table of text1 sequences
        """
        if min_len is None:
            min_len = self.min_match_words

        words1 = text1.split()
        words2 = text2.split()

        if len(words1) < min_len or len(words2) < min_len:
            return []

        # Build hash table for all min_len-word sequences in text1
        # Key: hash value, Value: list of starting word positions
        BASE = 31
        MOD = (1 << 61) - 1

        def compute_hash(words, start, length):
            """Compute polynomial hash of a word sequence."""
            h = 0
            for i in range(length):
                word_hash = hash(words[start + i])
                h = (h * BASE + word_hash) % MOD
            return h

        # Index all min_len-word windows in text1
        text1_hashes = defaultdict(list)
        for i in range(len(words1) - min_len + 1):
            h = compute_hash(words1, i, min_len)
            text1_hashes[h].append(i)

        # Scan text2 and find matches
        matches = []
        matched_positions = set()  # Avoid overlapping matches

        for j in range(len(words2) - min_len + 1):
            h = compute_hash(words2, j, min_len)

            if h in text1_hashes:
                for i in text1_hashes[h]:
                    # Verify match (avoid hash collisions)
                    if words1[i:i + min_len] == words2[j:j + min_len]:
                        # Skip if this position is already part of a longer match
                        if (i, j) in matched_positions:
                            continue

                        # Extend match forward to find longest common substring
                        length = min_len
                        while (i + length < len(words1) and
                               j + length < len(words2) and
                               words1[i + length] == words2[j + length]):
                            length += 1

                        # Mark all positions as matched
                        for offset in range(length):
                            matched_positions.add((i + offset, j + offset))

                        # Calculate character offsets
                        char_pos1 = len(' '.join(words1[:i])) + (1 if i > 0 else 0)
                        char_pos2 = len(' '.join(words2[:j])) + (1 if j > 0 else 0)

                        match_text = ' '.join(words1[i:i + length])
                        matches.append({
                            'text': match_text,
                            'pos1': char_pos1,
                            'pos2': char_pos2,
                            'word_pos1': i,
                            'word_pos2': j,
                            'length': length
                        })

        # Sort by length (longest first) and deduplicate overlapping matches
        matches.sort(key=lambda x: x['length'], reverse=True)
        return self._deduplicate_matches(matches)

    def _deduplicate_matches(self, matches):
        """Remove matches that are substrings of longer matches."""
        if not matches:
            return []

        kept = []
        used_ranges1 = []
        used_ranges2 = []

        for match in matches:
            start1 = match['word_pos1']
            end1 = start1 + match['length']
            start2 = match['word_pos2']
            end2 = start2 + match['length']

            # Check if this match overlaps with an already-kept match
            overlaps = False
            for (s1, e1), (s2, e2) in zip(used_ranges1, used_ranges2):
                if start1 < e1 and end1 > s1 and start2 < e2 and end2 > s2:
                    overlaps = True
                    break

            if not overlaps:
                kept.append(match)
                used_ranges1.append((start1, end1))
                used_ranges2.append((start2, end2))

        return kept

    # ==========================================================================
    # ALGORITHM 5: TF-IDF + Cosine Similarity
    # ==========================================================================

    @staticmethod
    def tfidf_cosine(texts):
        """
        Compute TF-IDF vectors and cosine similarity for all document pairs.

        TF-IDF (Term Frequency - Inverse Document Frequency) weights words
        by their importance: common words across all docs get low weight,
        distinctive words get high weight.

        Algorithm:
            1. Compute term frequency for each word in each document
            2. Compute inverse document frequency across the corpus
            3. Build TF-IDF vectors
            4. Compute cosine similarity for each pair

        Args:
            texts (dict): Mapping of doc_name → preprocessed text.

        Returns:
            dict: Mapping of (doc_name1, doc_name2) → cosine similarity score.

        Time Complexity: O(D * V + D² * V) where D = docs, V = vocabulary size
        Space Complexity: O(D * V) for the TF-IDF matrix
        """
        doc_names = list(texts.keys())
        n_docs = len(doc_names)

        # Step 1: Build vocabulary and compute term frequencies
        vocab = {}  # word → index
        doc_word_counts = []  # list of {word: count} for each doc
        doc_word_totals = []  # total words per doc

        for name in doc_names:
            words = texts[name].split()
            word_counts = defaultdict(int)
            for word in words:
                if word not in vocab:
                    vocab[word] = len(vocab)
                word_counts[word] += 1
            doc_word_counts.append(word_counts)
            doc_word_totals.append(len(words))

        vocab_size = len(vocab)
        if vocab_size == 0:
            return {}

        # Step 2: Compute IDF (Inverse Document Frequency)
        # IDF(word) = log(N / df(word)) where df = # docs containing the word
        doc_freq = defaultdict(int)
        for word_counts in doc_word_counts:
            for word in word_counts:
                doc_freq[word] += 1

        idf = {}
        for word, df in doc_freq.items():
            idf[word] = math.log(n_docs / df) if df > 0 else 0

        # Step 3: Build TF-IDF vectors (sparse representation)
        tfidf_vectors = []
        for idx, word_counts in enumerate(doc_word_counts):
            total = doc_word_totals[idx]
            vector = {}
            for word, count in word_counts.items():
                tf = count / total if total > 0 else 0
                vector[vocab[word]] = tf * idf.get(word, 0)
            tfidf_vectors.append(vector)

        # Step 4: Cosine similarity for all pairs
        def cosine_sim(v1, v2):
            """Compute cosine similarity between two sparse vectors."""
            # Dot product
            dot = 0
            common_keys = set(v1.keys()) & set(v2.keys())
            for key in common_keys:
                dot += v1[key] * v2[key]

            # Magnitudes
            mag1 = math.sqrt(sum(v * v for v in v1.values())) if v1 else 0
            mag2 = math.sqrt(sum(v * v for v in v2.values())) if v2 else 0

            if mag1 == 0 or mag2 == 0:
                return 0.0
            return dot / (mag1 * mag2)

        results = {}
        for i in range(n_docs):
            for j in range(i + 1, n_docs):
                pair = tuple(sorted([doc_names[i], doc_names[j]]))
                results[pair] = cosine_sim(tfidf_vectors[i], tfidf_vectors[j])

        return results

    # ==========================================================================
    # COMPARISON & SCANNING
    # ==========================================================================

    def compare(self, doc1_name, doc1_text, doc2_name, doc2_text,
                doc1_original=None, doc2_original=None):
        """
        Compare two documents and return detailed similarity results.

        Combines MinHash Jaccard estimate, TF-IDF cosine similarity,
        Rabin-Karp exact matches, and optional synonym matches.

        Args:
            doc1_name (str): Name of document 1.
            doc1_text (str): Preprocessed text of document 1.
            doc2_name (str): Name of document 2.
            doc2_text (str): Preprocessed text of document 2.
            doc1_original (str): Original (unprocessed) text of doc 1 (for line numbers).
            doc2_original (str): Original (unprocessed) text of doc 2 (for line numbers).

        Returns:
            dict: Comparison results with keys:
                - 'doc1': doc1 name
                - 'doc2': doc2 name
                - 'jaccard_similarity': MinHash-estimated Jaccard similarity
                - 'cosine_similarity': TF-IDF cosine similarity
                - 'overall_similarity': Weighted combination
                - 'exact_matches': List of Rabin-Karp matches
                - 'synonym_matches': List of synonym-based near-matches
                - 'match_highlights': Highlighted text data for both docs
        """
        # 1. Shingling + MinHash similarity
        shingles1 = self.shingle(doc1_text)
        shingles2 = self.shingle(doc2_text)

        sig1 = self.minhash_signature(shingles1)
        sig2 = self.minhash_signature(shingles2)
        jaccard = self.minhash_similarity(sig1, sig2)

        # 2. TF-IDF cosine similarity
        tfidf_results = self.tfidf_cosine({doc1_name: doc1_text, doc2_name: doc2_text})
        pair_key = tuple(sorted([doc1_name, doc2_name]))
        cosine = tfidf_results.get(pair_key, 0.0)

        # 3. Rabin-Karp exact matches
        exact_matches = self.rabin_karp_match(doc1_text, doc2_text)

        # Add line numbers if original texts are available
        if doc1_original and doc2_original:
            lines_map1 = get_lines_map(doc1_original)
            lines_map2 = get_lines_map(doc2_original)
            for match in exact_matches:
                pos1 = min(match['pos1'], len(lines_map1) - 1) if lines_map1 else 0
                pos2 = min(match['pos2'], len(lines_map2) - 1) if lines_map2 else 0
                match['line1'] = lines_map1[pos1] if lines_map1 else 0
                match['line2'] = lines_map2[pos2] if lines_map2 else 0

        # 4. Synonym matches (extension)
        synonym_matches = []
        if synonyms_available():
            words1 = doc1_text.split()
            words2 = doc2_text.split()
            # Only check synonym matches if documents aren't already highly similar
            if jaccard < 0.8 and len(words1) < 5000 and len(words2) < 5000:
                synonym_matches = find_synonym_matches(
                    words1, words2, k=self.k, min_similarity=0.8
                )
                # Limit to top 20 synonym matches
                synonym_matches = sorted(
                    synonym_matches, key=lambda x: x['similarity'], reverse=True
                )[:20]

        # 5. Overall similarity (weighted combination)
        # Weight: 40% Jaccard, 30% Cosine, 30% match coverage
        words1_count = len(doc1_text.split())
        words2_count = len(doc2_text.split())
        total_match_words = sum(m['length'] for m in exact_matches)
        match_coverage = (2 * total_match_words) / (words1_count + words2_count) if (words1_count + words2_count) > 0 else 0
        match_coverage = min(match_coverage, 1.0)

        overall = 0.4 * jaccard + 0.3 * cosine + 0.3 * match_coverage

        # 6. Generate highlight data
        highlights1 = self._generate_highlights(doc1_text, exact_matches, is_doc1=True)
        highlights2 = self._generate_highlights(doc2_text, exact_matches, is_doc1=False)

        return {
            'doc1': doc1_name,
            'doc2': doc2_name,
            'jaccard_similarity': round(jaccard, 4),
            'cosine_similarity': round(cosine, 4),
            'match_coverage': round(match_coverage, 4),
            'overall_similarity': round(overall, 4),
            'exact_matches': exact_matches,
            'synonym_matches': synonym_matches,
            'highlights': {
                'doc1': highlights1,
                'doc2': highlights2
            }
        }

    def _generate_highlights(self, text, matches, is_doc1=True):
        """
        Generate highlighted HTML for a document, marking matched passages in red.

        Args:
            text (str): Preprocessed document text.
            matches (list): List of match dicts from rabin_karp_match.
            is_doc1 (bool): Whether this is document 1 (uses pos1) or document 2 (uses pos2).

        Returns:
            str: HTML string with matching passages wrapped in <mark> tags.
        """
        words = text.split()
        # Determine which positions are matched
        matched_word_indices = set()
        for match in matches:
            start = match['word_pos1'] if is_doc1 else match['word_pos2']
            length = match['length']
            for offset in range(length):
                matched_word_indices.add(start + offset)

        # Build HTML
        html_parts = []
        in_match = False
        for i, word in enumerate(words):
            if i in matched_word_indices:
                if not in_match:
                    html_parts.append('<mark class="plagiarism-highlight">')
                    in_match = True
                html_parts.append(word + ' ')
            else:
                if in_match:
                    html_parts.append('</mark>')
                    in_match = False
                html_parts.append(word + ' ')
        if in_match:
            html_parts.append('</mark>')

        return ''.join(html_parts)

    def scan_folder(self, folder_path=None, file_texts=None, file_originals=None):
        """
        Compare all document pairs in a folder or from provided texts.

        Pipeline:
            1. Parse & preprocess all documents
            2. Compute shingles → MinHash signatures
            3. LSH to find candidate pairs
            4. Detailed comparison for each candidate pair
            5. Filter by threshold

        Args:
            folder_path (str): Path to folder containing documents (optional).
            file_texts (dict): Pre-parsed {filename: preprocessed_text} (optional).
            file_originals (dict): Pre-parsed {filename: original_text} (optional).

        Returns:
            dict: Scan results with keys:
                - 'total_documents': Number of documents scanned
                - 'total_pairs_checked': Number of candidate pairs checked
                - 'flagged_pairs': Number of pairs above threshold
                - 'results': List of comparison results (sorted by similarity)
                - 'all_results': All comparison results including below threshold
        """
        import os
        import time
        from parser import parse_document, preprocess

        start_time = time.time()

        # Step 1: Load and preprocess documents
        texts = {}       # preprocessed
        originals = {}   # original

        if file_texts:
            texts = file_texts
            originals = file_originals or {}
        elif folder_path:
            supported = {'.txt', '.docx', '.pdf'}
            for filename in os.listdir(folder_path):
                ext = os.path.splitext(filename)[1].lower()
                if ext in supported:
                    filepath = os.path.join(folder_path, filename)
                    try:
                        original = parse_document(filepath)
                        originals[filename] = original
                        texts[filename] = preprocess(original)
                    except Exception as e:
                        print(f"Warning: Could not parse {filename}: {e}")

        if len(texts) < 2:
            return {
                'total_documents': len(texts),
                'total_pairs_checked': 0,
                'flagged_pairs': 0,
                'results': [],
                'all_results': [],
                'scan_time': 0
            }

        # Step 2: Compute shingles and MinHash signatures
        shingles = {name: self.shingle(text) for name, text in texts.items()}
        signatures = {name: self.minhash_signature(s) for name, s in shingles.items()}

        # Step 3: LSH to find candidate pairs
        candidates = self.lsh_candidates(signatures)

        # If few documents, also do exhaustive comparison
        doc_names = list(texts.keys())
        if len(doc_names) <= 20:
            # For small sets, check all pairs to ensure nothing is missed
            for i in range(len(doc_names)):
                for j in range(i + 1, len(doc_names)):
                    candidates.add(tuple(sorted([doc_names[i], doc_names[j]])))

        # Step 4: Detailed comparison for each candidate pair
        all_results = []
        for doc1_name, doc2_name in candidates:
            result = self.compare(
                doc1_name, texts[doc1_name],
                doc2_name, texts[doc2_name],
                originals.get(doc1_name),
                originals.get(doc2_name)
            )
            all_results.append(result)

        # Also compute TF-IDF for the full corpus
        tfidf_scores = self.tfidf_cosine(texts)

        # Update cosine similarity with corpus-wide TF-IDF
        for result in all_results:
            pair_key = tuple(sorted([result['doc1'], result['doc2']]))
            if pair_key in tfidf_scores:
                result['cosine_similarity'] = round(tfidf_scores[pair_key], 4)
                # Recalculate overall with updated cosine
                result['overall_similarity'] = round(
                    0.4 * result['jaccard_similarity'] +
                    0.3 * result['cosine_similarity'] +
                    0.3 * result['match_coverage'],
                    4
                )

        # Step 5: Sort and filter
        all_results.sort(key=lambda x: x['overall_similarity'], reverse=True)
        flagged = [r for r in all_results if r['overall_similarity'] >= self.threshold]

        elapsed = time.time() - start_time

        return {
            'total_documents': len(texts),
            'total_pairs_checked': len(candidates),
            'flagged_pairs': len(flagged),
            'results': flagged,
            'all_results': all_results,
            'scan_time': round(elapsed, 3)
        }
