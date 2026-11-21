"""Carrega o UnityPy no ambiente do kit, com stubs para dependências compiladas ausentes.

- lz4: decodificador LZ4 de bloco em Python puro (só leitura; a escrita salva sem compressão).
- brotli/texture2ddecoder/etcpak/astc_encoder/fmod_toolkit: stubs (não usados no pipeline).
- Tabela CommonString do Unity embutida: o arquivo .tpk do UnityPy fica no Git LFS e
  normalmente não vem no clone; os bundles do jogo trazem a TypeTree, então só a tabela
  de nomes comuns é necessária.
Se o UnityPy "de verdade" (pip) estiver instalado e funcional, ele é usado sem alterações.
"""
import os, sys, types, importlib

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def env_path():
    p = os.environ.get("TCGUP_ENV")
    if not p and os.path.exists(os.path.join(KIT, ".env_path")):
        p = open(os.path.join(KIT, ".env_path")).read().strip()
    return p

def _lz4_module():
    lz4 = types.ModuleType("lz4"); block = types.ModuleType("lz4.block")
    def decompress(src, uncompressed_size=-1, return_bytearray=False):
        src = memoryview(bytes(src)); dst = bytearray(); i = 0; n = len(src)
        while i < n:
            t = src[i]; i += 1; l = t >> 4
            if l == 15:
                while True:
                    b = src[i]; i += 1; l += b
                    if b != 255: break
            dst += src[i:i+l]; i += l
            if i >= n: break
            off = src[i] | (src[i+1] << 8); i += 2; m = t & 15
            if m == 15:
                while True:
                    b = src[i]; i += 1; m += b
                    if b != 255: break
            m += 4; s = len(dst) - off
            if off >= m: dst += dst[s:s+m]
            else:
                for k in range(m): dst.append(dst[s+k])
        return dst if return_bytearray else bytes(dst)
    def compress(*a, **k): raise NotImplementedError("lz4 stub: salve com packer='none'")
    block.decompress = decompress; block.compress = compress; lz4.block = block
    return lz4, block

def _stub(name):
    m = types.ModuleType(name)
    def __getattr__(n): raise ImportError(f"{name} indisponível (stub do kit)")
    m.__getattr__ = __getattr__
    return m

COMMON_STRINGS = ["AABB","AnimationClip","AnimationCurve","AnimationState","Array","Base","BitField","bitset","bool","char","ColorRGBA","Component","data","deque","double","dynamic_array","FastPropertyName","first","float","Font","GameObject","Generic Mono","GradientNEW","GUID","GUIStyle","int","list","long long","map","Matrix4x4f","MdFour","MonoBehaviour","MonoScript","m_ByteSize","m_Curve","m_EditorClassIdentifier","m_EditorHideFlags","m_Enabled","m_ExtensionPtr","m_GameObject","m_Index","m_IsArray","m_IsStatic","m_MetaFlag","m_Name","m_ObjectHideFlags","m_PrefabInternal","m_PrefabParentObject","m_Script","m_StaticEditorFlags","m_Type","m_Version","Object","pair","PPtr<Component>","PPtr<GameObject>","PPtr<Material>","PPtr<MonoBehaviour>","PPtr<MonoScript>","PPtr<Object>","PPtr<Prefab>","PPtr<Sprite>","PPtr<TextAsset>","PPtr<Texture>","PPtr<Texture2D>","PPtr<Transform>","Prefab","Quaternionf","Rectf","RectInt","RectOffset","second","set","short","size","SInt16","SInt32","SInt64","SInt8","staticvector","string","TextAsset","TextMesh","Texture","Texture2D","Transform","TypelessData","UInt16","UInt32","UInt64","UInt8","unsigned int","unsigned long long","unsigned short","vector","Vector2f","Vector3f","Vector4f","m_ScriptingClassIdentifier","Gradient","Type*","int2_storage","int3_storage","BoundsInt","m_CorrespondingSourceObject","m_PrefabInstance","m_PrefabAsset","FileSize","Hash128","RenderingLayerMask"]

def load_unitypy():
    env = env_path()
    if env and os.path.join(env, "pylib") not in sys.path:
        sys.path.insert(0, os.path.join(env, "pylib"))
    try:
        import lz4.block  # noqa
    except ImportError:
        lz4, block = _lz4_module(); sys.modules["lz4"] = lz4; sys.modules["lz4.block"] = block
    for name in ("brotli", "texture2ddecoder", "etcpak", "astc_encoder", "fmod_toolkit"):
        try: importlib.import_module(name)
        except ImportError: sys.modules[name] = _stub(name)
    import UnityPy
    import UnityPy.helpers.Tpk as T, UnityPy.helpers.TypeTreeNode as N
    try:
        T.get_common_strings()
    except Exception:
        table = {}; off = 0
        for s in COMMON_STRINGS: table[off] = s; off += len(s) + 1
        f = lambda version=None: table
        T.get_common_strings = f; N.get_common_strings = f
    return UnityPy
