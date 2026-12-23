import re
import setuptools
from os import path
# from setuptools.command.install import install


# class PostInstallCommand(install):
#     """Post-installation for installation mode."""
#     messages = []
# 
#     def run(self):
#         install.run(self)
#         # PUT YOUR POST-INSTALL SCRIPT HERE or CALL A FUNCTION
#         import os
#         import shutil
# 
#         # Creating a dictionary with IDD paths, IDD backups paths and the first line to modify
#         dict_lines = {
#             'EnergyPlus 25.1.0': [r"C:\EnergyPlusV25-1-0\Energy+.idd", r"C:\EnergyPlusV25-1-0\Energy+_backup.idd", 84912],
#             'EnergyPlus 24.2.0': [r"C:\EnergyPlusV24-2-0\Energy+.idd", r"C:\EnergyPlusV24-2-0\Energy+_backup.idd", 84877],
#             'EnergyPlus 24.1.0': [r"C:\EnergyPlusV24-1-0\Energy+.idd", r"C:\EnergyPlusV24-1-0\Energy+_backup.idd", 84380],
#             'EnergyPlus 23.2.0': [r"C:\EnergyPlusV23-2-0\Energy+.idd", r"C:\EnergyPlusV23-2-0\Energy+_backup.idd", 84284],
#             'EnergyPlus 23.1.0': [r"C:\EnergyPlusV23-1-0\Energy+.idd", r"C:\EnergyPlusV23-1-0\Energy+_backup.idd", 83101],
#             'EnergyPlus 22.2.0': [r"C:\EnergyPlusV22-2-0\Energy+.idd", r"C:\EnergyPlusV22-2-0\Energy+_backup.idd", 82643],
#             'EnergyPlus 22.1.0': [r"C:\EnergyPlusV22-1-0\Energy+.idd", r"C:\EnergyPlusV22-1-0\Energy+_backup.idd", 81925],
#             'EnergyPlus 9.6.0': [r"C:\EnergyPlusV9-6-0\Energy+.idd", r"C:\EnergyPlusV9-6-0\Energy+_backup.idd", 81798],
#             'EnergyPlus 9.5.0': [r"C:\EnergyPlusV9-5-0\Energy+.idd", r"C:\EnergyPlusV9-5-0\Energy+_backup.idd", 80493],
#             'EnergyPlus 9.4.0': [r"C:\EnergyPlusV9-4-0\Energy+.idd", r"C:\EnergyPlusV9-4-0\Energy+_backup.idd", 80526],
#             'EnergyPlus 9.3.0': [r"C:\EnergyPlusV9-3-0\Energy+.idd", r"C:\EnergyPlusV9-3-0\Energy+_backup.idd", 80397],
#             'EnergyPlus 9.2.0': [r"C:\EnergyPlusV9-2-0\Energy+.idd", r"C:\EnergyPlusV9-2-0\Energy+_backup.idd", 79641],
#             'EnergyPlus 9.1.0': [r"C:\EnergyPlusV9-1-0\Energy+.idd", r"C:\EnergyPlusV9-1-0\Energy+_backup.idd", 79116],
#             'EnergyPlus 9.0.0': [r"C:\EnergyPlusV9-0-0\Energy+.idd", r"C:\EnergyPlusV9-0-0\Energy+_backup.idd", 78635],
#         }
# 
#         new_lines_no = 7500
# 
#         # global messages
#         # messages = []
# 
#         # Iterating through EnergyPlus versions
#         for i in dict_lines:
#             # Renaming the original IDD file to keep it as a backup
#             try:
#                 os.rename(dict_lines[i][0], dict_lines[i][1])
#             except FileExistsError:
#                 message = f'The file Energy+_backup.idd already exists, therefore this script has already been run for {i}.'
#                 print(message)
#                 PostInstallCommand.messages.append(message)
#                 os.remove(dict_lines[i][0])
#                 # os.rename(dict_lines[i][1], dict_lines[i][0])
#                 shutil.copy(dict_lines[i][1], dict_lines[i][0])
#                 # continue
#             except FileNotFoundError:
#                 message = f'The file Energy+.idd has not been found, therefore {i} is not installed at default path.'
#                 print(message)
#                 PostInstallCommand.messages.append(message)
#                 continue
#             # Reading the content of the IDD
#             with open(dict_lines[i][1], 'r') as file:
#                 data = file.readlines()
#             # Making amendments in variable data
#             data[dict_lines[i][2]] = data[dict_lines[i][2]].replace(';', ',')
#             for j in range(503, new_lines_no + 1):
#                 if j == 503:
#                     line = dict_lines[i][2] + 1
#                 if j == new_lines_no:
#                     data.insert(line, f'A{j};\n')
#                 else:
#                     data.insert(line, f'A{j},\n')
#                 line = line + 1
# 
#             # Overwriting the IDD with the amendments in variable data
#             with open(dict_lines[i][0], 'w') as file:
#                 file.writelines(data)
#                 message = f"{i}'s IDD has been correctly modified. {new_lines_no} lines have been added to the object EnergyManagementSystem:Program."
#             print(message)
#             PostInstallCommand.messages.append(message)



this_directory = path.abspath(path.dirname(__file__))
with open(path.join(this_directory, 'README.md'), encoding='utf-8') as f:
    long_description = f.read()

# The version, read from accim/__init__.py without importing accim: the package is not on the path of an isolated
# build (pyproject.toml), and importing it would need its dependencies before they are installed
with open(path.join(this_directory, 'accim', '__init__.py'), encoding='utf-8') as f:
    VERSION = re.search(r"^__version__ = '([^']+)'", f.read(), re.MULTILINE).group(1)

# The example files (accim/sample_files: notebooks, IDFs, EPWs, CSVs...) are
# NOT shipped with the core 'accim' distribution. They are published as a
# separate distribution, 'accim-samples', built by
# packaging/build_samples_dist.py, which installs them into
# site-packages/accim/sample_files. Installation options:
#   pip install accim            -> library only (lightweight)
#   pip install "accim[samples]" -> library + sample files (same version)
SAMPLES_DIST_NAME = 'accim-samples'
SAMPLES_PACKAGES = ['accim.sample_files', 'accim.sample_files.*']
# The tests of the repository are not part of the distribution (find_packages finds tests/__init__.py)
TEST_PACKAGES = ['tests', 'tests.*']

setuptools.setup(
    name='accim',
    version=VERSION,
    description='Transforms PMV-based into adaptive setpoint temperature EnergyPlus building energy models',
    long_description=long_description,
    long_description_content_type='text/markdown',
    url='https://github.com/dsanchez-garcia/accim',
    author='Daniel Sánchez-García',
    author_email='daniel.sanchezgarcia@uca.es',
    license='GPL-3.0-or-later',
    license_files=('LICENSE',),
    classifiers=[
        'Programming Language :: Python :: 3',
        'Intended Audience :: Science/Research',
        'Operating System :: Microsoft :: Windows',
        'Topic :: Scientific/Engineering'
        ],
    packages=setuptools.find_packages(exclude=SAMPLES_PACKAGES + TEST_PACKAGES),
    # package_data={
    #    '': [
    #        '*.csv',
    #        '*.idf',
    #        '*.epw',
    #        '*.eso',
    #        '*.jpg',
    #        '*.png',
    #        '*.xlsx',
    #        '*.xls',
    #        '*.ipynb'
    #         ]
    #    },
    include_package_data=True,
    # Safety net in addition to 'prune accim/sample_files' in MANIFEST.in.
    exclude_package_data={'accim': ['sample_files/*']},
    python_requires='>=3.9',
    install_requires=[
        'scikit-learn',
        'eppy>=0.5.63',
        'pycountry',
        'geopy',
        # accim.data.epw_names.give_address asks OpenStreetMap with requests when geopy cannot reach it
        'requests',
        'matplotlib',
        'numpy',
        'pandas',
        # pandas writes the XLSX files of Table and accim.parametric_and_optimisation with openpyxl
        'openpyxl>=3.1.5',
        'datapackage',
        'unidecode',
        'besos',
        # besos needs pyehub, which imports pulp.apis.cplex_api and the other
        # pulp.apis.*_api modules that PuLP 4.0 renamed.
        'pulp<4',
        # SALib 1.5.2 is the oldest SALib that works with NumPy 2 and pandas 3, which pip installs with accim: SALib
        # 1.4.8 uses np.NAN and ndarray.ptp, which NumPy 2 has not, and SALib 1.5.0 and 1.5.1 give a list to
        # pandas.unique, which pandas 3 refuses (the tests of the sensitivity analysis fail with them, 2026-12-22).
        # The functions of SALib take every argument that accim.parametric_and_optimisation gives them since SALib
        # 1.4.8 (SALib.sample.sobol is of SALib 1.4.6, and the argument scaled of SALib.analyze.morris.analyze, of
        # SALib 1.4.8). SALib 1.5.2 requires NumPy 2.0 or later
        'SALib>=1.5.2',
        'seaborn',
        # The YAML files of the comfort standards defined by their data (accim.sim.standards.load_comfort_standards)
        'pyyaml',
        # 'shutil',
        # 'glob'
        ],
    extras_require={
        'samples': [f'{SAMPLES_DIST_NAME}=={VERSION}'],
        # The future weather files with pyfwg (accim.data.morphing.morph_epws(engine='pyfwg')), and the typical
        # meteorological years and EPW files of pyweatherfiles
        'weather': ['pyfwg>=0.4.0', 'pyweatherfiles'],
        # The setpoints of the ATHB and of the SET (accim.sim.comfort_hooks), with pmv_athb and set_tmp of
        # pythermalcomfort (Python 3.11 or later)
        'comfort': ['pythermalcomfort>=4.8; python_version >= "3.11"'],
        },
    # The graphical user interface (accim.gui, with tkinter)
    entry_points={
        'console_scripts': ['accim-gui = accim.gui:main'],
        },
    # scripts=['bin/addAccis.py'],
    keywords=[
        'adaptive thermal comfort',
        'building energy model',
        'building performance simulation',
        'energy efficiency'
        ],
#     cmdclass={
#         'install': PostInstallCommand
#     }
    )

# print('IDD modifications:')
# print(PostInstallCommand.messages, sep='\n')