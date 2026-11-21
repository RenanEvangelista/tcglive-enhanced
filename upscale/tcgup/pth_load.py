import zipfile, pickle, numpy as np
DT={'FloatStorage':np.float32,'HalfStorage':np.float16,'LongStorage':np.int64,'IntStorage':np.int32}
def load(path):
    z=zipfile.ZipFile(path); root=z.namelist()[0].split('/')[0]
    class U(pickle.Unpickler):
        def find_class(self, mod, name):
            if mod=='torch._utils' and name=='_rebuild_tensor_v2':
                def rb(storage, off, size, stride, *a):
                    if not size: return storage[off:off+1].reshape(())
                    return np.lib.stride_tricks.as_strided(storage[off:], size, [s*storage.itemsize for s in stride]).copy()
                return rb
            if mod=='torch' and name in DT: return name
            if mod=='collections' and name=='OrderedDict':
                import collections; return collections.OrderedDict
            return super().find_class(mod,name)
        def persistent_load(self, pid):
            _, stype, key, loc, n = pid
            return np.frombuffer(z.read(f'{root}/data/{key}'), DT[stype if isinstance(stype,str) else stype])
    return U(z.open(f'{root}/data.pkl')).load()
