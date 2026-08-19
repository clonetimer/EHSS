# V0.5.0验证命令

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j2
ctest --test-dir build --output-on-failure
./build/ehss_tests
./build/ehss_tl_tests
python3 python/test_tl_ctypes.py --library build/libehss.so
./build/ehss_tl_cli --profile simscape --stop 3 --output-dt 0.001 --output results/simscape
./build/ehss_tl_cli --profile diagnosis --stop 3 --output-dt 0.001 --output results/diagnosis
./build/ehss_dataset_cli --stop 3 --output-dt 0.002 --output results/diagnosis_dataset
./build/ehss_dataset_cli --identifiability-designed --stop 0.8 --output-dt 0.01 --output results/identifiability
python3 python/analyze_identifiability.py --dataset results/identifiability --output results/identifiability_report --fault-start 0.40
```

Sanitizer构建应使用ASan/UBSan并执行CTest。正式Simscape对齐需在MATLAB环境导出参考CSV。
