from setuptools import setup
import os
from glob import glob

package_name = 'viper_cpp_driver'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'cpp_sdk'), glob('cpp_sdk/*')),
        (os.path.join('share', package_name, 'config'), glob('config/*.yaml')),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Mahanthesh Ramchandra',
    maintainer_email='mxr1007@case.edu',
    description='ROS2 driver for Polhemus Viper using C++ SDK',
    license='MIT',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'viper_node = viper_cpp_driver.viper_wrapper_node:main',
        ],
    },
)
