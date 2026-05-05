-- SQL Setup for DocGuard Database
-- Run this script in your MySQL environment to manually create the database and tables.

-- Create the database if it doesn't exist
CREATE DATABASE IF NOT EXISTS docguard;
USE docguard;

-- Table to store high-level scan information
CREATE TABLE IF NOT EXISTS scans (
    id VARCHAR(8) PRIMARY KEY,
    total_documents INT,
    total_pairs_checked INT,
    flagged_pairs INT,
    scan_time REAL,
    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- Table to store individual detailed comparison results for a scan
CREATE TABLE IF NOT EXISTS scan_results (
    id INT AUTO_INCREMENT PRIMARY KEY,
    scan_id VARCHAR(8),
    doc1 VARCHAR(255),
    doc2 VARCHAR(255),
    overall_similarity REAL,
    jaccard_similarity REAL,
    cosine_similarity REAL,
    FOREIGN KEY(scan_id) REFERENCES scans(id) ON DELETE CASCADE
);

-- Note: The Python application handles all INSERT operations automatically 
-- whenever a user performs a scan on the website.
