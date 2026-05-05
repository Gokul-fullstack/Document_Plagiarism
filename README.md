# DocGuard — Offline Plagiarism Detection

DocGuard is a robust, privacy-respecting document plagiarism detection tool that runs completely offline. Documents are processed locally and never leave your machine.

It utilizes a combination of five advanced Design and Analysis of Algorithms (DAA) techniques to detect text overlaps, exact matches, and paraphrased content:

1. **k-Shingling** - Converts documents into overlapping k-word sequences for set-based comparison.
2. **MinHash** - Efficiently estimates Jaccard similarity without full comparisons.
3. **Locality-Sensitive Hashing (LSH)** - Quickly identifies candidate pairs without O(n²) comparisons.
4. **Rabin-Karp Rolling Hash** - Locates exact matching word sequences.
5. **TF-IDF + Cosine Similarity** - Measures overall document similarity weighted by word importance.
6. **WordNet Synonym Detection** - Identifies paraphrased content where original words are replaced with synonyms.

## Setup

1. Clone the repository
2. Install dependencies: `pip install -r requirements.txt`
3. Initialize the database using `database_setup.sql`
4. Run the application: `python app.py`

*Please see `report.md` for a comprehensive breakdown of the underlying algorithms and data structures.*
