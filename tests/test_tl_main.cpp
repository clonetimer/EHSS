#include <exception>
#include <iostream>

void run_tl_component_tests();

int main() {
    try {
        run_tl_component_tests();
        std::cout << "TL test groups: 13, failures: 0\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << "TL TEST FAILURE: " << e.what() << '\n';
        return 1;
    }
}
