"""Quick test of the plagiarism detector pipeline."""
from detector import PlagiarismDetector

d = PlagiarismDetector(k=5, threshold=0.3)
results = d.scan_folder('sample_docs')

print(f"Total docs: {results['total_documents']}")
print(f"Pairs checked: {results['total_pairs_checked']}")
print(f"Flagged: {results['flagged_pairs']}")
print(f"Scan time: {results['scan_time']}s")
print()

for r in results['all_results']:
    doc1 = r['doc1']
    doc2 = r['doc2']
    overall = r['overall_similarity']
    jaccard = r['jaccard_similarity']
    cosine = r['cosine_similarity']
    matches = len(r['exact_matches'])
    print(f"{doc1} vs {doc2}:")
    print(f"  Overall={overall}, Jaccard={jaccard}, Cosine={cosine}, Matches={matches}")
    for m in r['exact_matches'][:3]:
        text = m['text'][:80]
        print(f"  Match ({m['length']} words): \"{text}...\"")
    print()
