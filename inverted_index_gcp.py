import itertools
import pickle
import struct
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path


def get_bucket(bucket_name):
    from google.cloud import storage
    return storage.Client().bucket(bucket_name)


def _open(path, mode, bucket=None):
    if bucket is None:
        return open(path, mode)
    return bucket.blob(path).open(mode)

# Keep the course block size so existing offsets still work.
BLOCK_SIZE = 1999998

class MultiFileWriter:
    """ Sequential binary writer to multiple files of up to BLOCK_SIZE each. """
    def __init__(self, base_dir, name, bucket_name=None):
        self._base_dir = Path(base_dir)
        self._name = name
        self._bucket = None if bucket_name is None else get_bucket(bucket_name)
        self._numbers = itertools.count()
        self._next_file()

    def _next_file(self):
        self.filename = f'{self._name}_{next(self._numbers):03}.bin'
        self._f = _open(str(self._base_dir / self.filename), 'wb', self._bucket)

    def write(self, b):
        locs = []
        b = memoryview(b)
        while b:
            pos = self._f.tell()
            remaining = BLOCK_SIZE - pos
            # if the current file is full, close and open a new one.
            if remaining == 0:
                self._f.close()
                self._next_file()
                pos, remaining = 0, BLOCK_SIZE
            self._f.write(bytes(b[:remaining]))
            locs.append((self.filename, pos))
            b = b[remaining:]
        return locs

    def close(self):
        self._f.close()

class MultiFileReader:
    """ Sequential binary reader of multiple files of up to BLOCK_SIZE each. """
    def __init__(self, base_dir, bucket_name=None):
        self._base_dir = Path(base_dir)
        self._bucket = None if bucket_name is None else get_bucket(bucket_name)
        self._open_files = {}

    def read(self, locs, n_bytes):
        b = []
        for f_name, offset in locs:
            f_name = str(self._base_dir / Path(f_name).name)
            if f_name not in self._open_files:
                if len(self._open_files) >= 32:
                    self.close()
                    self._open_files.clear()
                self._open_files[f_name] = _open(f_name, 'rb', self._bucket)
            f = self._open_files[f_name]
            f.seek(offset)
            n_read = min(n_bytes, BLOCK_SIZE - offset)
            b.append(f.read(n_read))
            if len(b[-1]) != n_read:
                raise EOFError(f_name)
            n_bytes -= n_read
        if n_bytes or any(len(chunk) == 0 for chunk in b):
            raise EOFError('Incomplete posting')
        return b''.join(b)

    def close(self):
        for f in self._open_files.values():
            f.close()

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
        return False

POSTING = struct.Struct('>IH')
TUPLE_SIZE = POSTING.size


class InvertedIndex:
    def __init__(self, docs=None):
        """ Initializes the inverted index and add documents to it (if provided).
        Parameters:
        -----------
          docs: dict mapping doc_id to list of tokens
        """
        # stores document frequency per term
        self.df = Counter()
        # stores total frequency per term
        self.term_total = Counter()
        # stores posting list per term while building the index (internally),
        # otherwise too big to store in memory.
        self._posting_list = defaultdict(list)
        # mapping a term to posting file locations, which is a list of
        # (file_name, offset) pairs. Since posting lists are big we are going to
        # write them to disk and just save their location in this list. We are
        # using the MultiFileWriter helper class to write fixed-size files and store
        # for each term/posting list its list of locations. The offset represents
        # the number of bytes from the beginning of the file where the posting list
        # starts.
        self.posting_locs = defaultdict(list)

        for doc_id, tokens in (docs or {}).items():
            self.add_doc(doc_id, tokens)

    def add_doc(self, doc_id, tokens):
        """ Adds a document to the index with a given `doc_id` and tokens. It counts
            the tf of tokens, then update the index (in memory, no storage
            side-effects).
        """
        w2cnt = Counter(tokens)
        self.term_total.update(w2cnt)
        for w, cnt in w2cnt.items():
            self.df[w] = self.df.get(w, 0) + 1
            self._posting_list[w].append((doc_id, cnt))

    def write_index(self, base_dir, name, bucket_name=None):
        """ Write the in-memory index to disk. Results in the file:
            (1) `name`.pkl containing the global term stats (e.g. df).
        """
        #### GLOBAL DICTIONARIES ####
        self._write_globals(base_dir, name, bucket_name)

    def _write_globals(self, base_dir, name, bucket_name):
        path = str(Path(base_dir) / f'{name}.pkl')
        bucket = None if bucket_name is None else get_bucket(bucket_name)
        with _open(path, 'wb', bucket) as f:
            pickle.dump(self, f)

    def __getstate__(self):
        """ Modify how the object is pickled by removing the internal posting lists
            from the object's state dictionary.
        """
        state = self.__dict__.copy()
        state.pop('_posting_list', None)
        return state

    def _decode(self, reader, word):
        data = reader.read(self.posting_locs[word], self.df[word] * TUPLE_SIZE)
        return POSTING.iter_unpack(data)

    def check_postings(self, base_dir, bucket_name=None):
        with closing(MultiFileReader(base_dir, bucket_name)) as reader:
            for word in self.posting_locs:
                previous = -1
                try:
                    for doc, tf in self._decode(reader, word):
                        if doc <= previous or tf == 0:
                            yield word, 'order'
                            break
                        previous = doc
                except EOFError:
                    yield word, 'short'

    def posting_lists_iter(self, base_dir, bucket_name=None):
        with closing(MultiFileReader(base_dir, bucket_name)) as reader:
            for word in self.posting_locs:
                yield word, self._decode(reader, word)

    def iter_postings(self, base_dir, word, bucket_name=None):
        if word not in self.posting_locs:
            return iter(())
        with closing(MultiFileReader(base_dir, bucket_name)) as reader:
            return self._decode(reader, word)

    def read_a_posting_list(self, base_dir, w, bucket_name=None):
        return list(self.iter_postings(base_dir, w, bucket_name))

    @staticmethod
    def write_a_posting_list(b_w_pl, base_dir, bucket_name=None):
        posting_locs = defaultdict(list)
        bucket_id, list_w_pl = b_w_pl

        with closing(MultiFileWriter(base_dir, bucket_id, bucket_name)) as writer:
            for w, pl in list_w_pl:
                # convert to bytes
                b = bytearray()
                for doc_id, tf in pl:
                    b.extend(POSTING.pack(doc_id, tf))
                locs = writer.write(b)
                # save file locations to index
                posting_locs[w].extend(locs)
            path = str(Path(base_dir) / f'{bucket_id}_posting_locs.pickle')
            bucket = None if bucket_name is None else get_bucket(bucket_name)
            with _open(path, 'wb', bucket) as f:
                pickle.dump(posting_locs, f)
        return bucket_id


    @staticmethod
    def read_index(base_dir, name, bucket_name=None):
        path = str(Path(base_dir) / f'{name}.pkl')
        bucket = None if bucket_name is None else get_bucket(bucket_name)
        with _open(path, 'rb', bucket) as f:
            return pickle.load(f)
