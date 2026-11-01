# ============================================================
# FILE: .\core\matrix_splitter.py
# ============================================================
import pandas as pd
import os
import shutil

class MatrixSplitter:
    def __init__(self, raw_dir):
        self.raw_dir = raw_dir
        # Create an archive directory to store original stacked files
        self.archive_dir = os.path.join(self.raw_dir, 'archive')
        os.makedirs(self.archive_dir, exist_ok=True)

    def split_stacked_report(self, filepath, filename):
        """
        Scans an Excel/CSV file for stacked tables (separated by blank rows).
        Uses Schema Sniffing to differentiate between random blank artifacts/spacers
        and genuine new tables to prevent unnecessary file fragmentation.
        """
        ext = filename.rsplit('.', 1)[1].lower()

        try:
            # 1. Read without headers so we don't accidentally consume a data row
            if ext == 'csv':
                df = pd.read_csv(filepath, header=None)
            elif ext in ['xlsx', 'xls']:
                df = pd.read_excel(filepath, header=None, engine='openpyxl')
            else:
                return [filename] # Skip splitting for SQL, JSON, Parquet

            # 2. Identify completely empty rows (the "gaps" between blocks)
            empty_rows = df.isnull().all(axis=1)

            if not empty_rows.any():
                return [filename]

            # 3. Split the dataframe into contiguous blocks separated by empty rows
            blocks = []
            current_block = []

            for idx, row in df.iterrows():
                if empty_rows[idx]:
                    if current_block:
                        blocks.append(pd.DataFrame(current_block))
                        current_block = []
                else:
                    current_block.append(row)

            if current_block:
                blocks.append(pd.DataFrame(current_block))

            if len(blocks) <= 1:
                return [filename]

            print(f"[Matrix Splitter] {len(blocks)} chunks detected in {filename}. Sniffing schemas...")

            # 4. Master Schema Sniffing & Intelligent Merging
            master_header = blocks[0].iloc[0].copy()
            tables = []
            current_table_blocks = [blocks[0]]

            for i in range(1, len(blocks)):
                sub_df = blocks[i]
                first_row = sub_df.iloc[0]

                # Heuristics to detect if the first row is a NEW Header or just Data
                has_nans = first_row.isnull().any()
                digit_ratio = first_row.astype(str).str.contains(r'\d').mean()
                matches_master = first_row.equals(master_header)

                # It is a NEW table header IF it explicitly matches the master header,
                # OR if it looks structurally like a header (no NaNs, minimal digits)
                is_new_header = matches_master or (not has_nans and digit_ratio < 0.1)

                if is_new_header:
                    # Finalize the current table and start a new one
                    tables.append(pd.concat(current_table_blocks, ignore_index=True))
                    current_table_blocks = [sub_df]
                    print(f"   -> Block {i+1} has a new Schema/Header. Slicing into new table.")
                else:
                    # It's just a continuation of data! (e.g., Year spacers, or random missing row artifacts)
                    current_table_blocks.append(sub_df)
                    print(f"   -> Block {i+1} is data continuation. Vacuuming blank space and merging.")

            if current_table_blocks:
                tables.append(pd.concat(current_table_blocks, ignore_index=True))

            # 5. The API Saver: If everything merged back together, do NOT split.
            if len(tables) == 1:
                print(f"[Matrix Splitter] All blocks seamlessly merged. No file split required.")
                return [filename]

            # 6. Save the genuinely distinct tables
            new_filenames = []
            base_name = filename.rsplit('.', 1)[0]

            for i, tbl_df in enumerate(tables):
                # Clean up completely empty columns for this specific table
                tbl_df = tbl_df.dropna(how='all', axis=1)

                # Promote the first row to be the local header
                tbl_df.columns = tbl_df.iloc[0]
                tbl_df = tbl_df[1:].reset_index(drop=True)
                tbl_df.columns.name = None

                if len(tbl_df) > 0:
                    new_filename = f"{base_name}_table_{i+1}.csv"
                    new_filepath = os.path.join(self.raw_dir, new_filename)
                    tbl_df.to_csv(new_filepath, index=False, header=True)
                    new_filenames.append(new_filename)

            # 7. Archive original file upon successful split
            if new_filenames:
                archive_path = os.path.join(self.archive_dir, filename)
                shutil.move(filepath, archive_path)
                print(f"[Matrix Splitter] Original file '{filename}' successfully moved to archive.")
                return new_filenames
            else:
                return [filename]

        except Exception as e:
            print(f"[Matrix Splitter] Failed to split {filename}: {e}")
            return [filename]
