// What the engine's Python code needs in the browser.
//
// PACKAGES: Pyodide packages that wardrobe_lab imports (the analysis, the styling rules
// and the local API: FastAPI and SQLAlchemy); their dependencies come from Pyodide's lock
// file. WHEELS: pure-Python packages the API needs that Pyodide does not ship, pinned to
// the versions the server is tested with and downloaded from PyPI once, each checked
// against PyPI's own SHA-256.
export const PACKAGES = [
  "numpy",
  "opencv-python",
  "scikit-learn",
  "pillow",
  "pydantic",
  "pyyaml",
  "sqlalchemy",
  "fastapi",
];

const PYPI = "https://files.pythonhosted.org/packages";
export const WHEELS = [
  {
    file: "pydantic_settings-2.16.4-py3-none-any.whl",
    url: `${PYPI}/d3/35/b4540541f66c9bd9508e44e1147af2032a43bed1f279a696c22dfa4e0e4e/pydantic_settings-2.16.4-py3-none-any.whl`,
    sha256: "4847e7bee4579e8cc3c74beb22e462807270811e6aaadb4d07271a481e9daa75",
  },
  {
    file: "python_multipart-0.0.37-py3-none-any.whl",
    url: `${PYPI}/ba/0c/7cac656d268ae5b1c7626759d5481e1235656c6dfd21db32d0c8cdd9f066/python_multipart-0.0.37-py3-none-any.whl`,
    sha256: "d5b93904aa435d764f9fe8136daf870671aeaba51655be8c1112131bfe8369cd",
  },
  {
    file: "alembic-1.20.1-py3-none-any.whl",
    url: `${PYPI}/11/3c/8740f5b4e1bd57333e4f84265b9b6363da4f7cf70f5622dd1e2fde7a0bd5/alembic-1.20.1-py3-none-any.whl`,
    sha256: "9970712cfb81ea26c8658d378aaa5b8f6ff9146e5bb111d70497c164016cf598",
  },
  {
    file: "mako-1.4.3-py3-none-any.whl",
    url: `${PYPI}/6d/a0/053d6af3e8f871e0073b4a36732d9e65be77a72e5434c31b94f6af78a6bb/mako-1.4.3-py3-none-any.whl`,
    sha256: "723296007c870bfd6b3f0c3230dba7198096e5269297ebf5e4eff9e7ffa39d4f",
  },
  {
    file: "python_dotenv-1.2.4-py3-none-any.whl",
    url: `${PYPI}/60/d1/38f3a3405989a89ac18390803e70c6ad7c7760da4f9b83cbeca0c44a0c72/python_dotenv-1.2.4-py3-none-any.whl`,
    sha256: "42269a8a5b3fd54ffa6f3d84b18abed50064717576b4ecf03dc4a55d8aa04fdc",
  },
];
