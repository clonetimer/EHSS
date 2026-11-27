// Research-only external driver; uses the existing EHSS core, not its CLI.
#include "ehss/dataset.hpp"
#include <algorithm>
#include <filesystem>
#include <iostream>
#include <stdexcept>
#include <string>
#include <set>
int main(int argc,char** argv){
 try {
  if(argc!=3) throw std::invalid_argument("usage: ehss_source_campaign OUTPUT motion|load_probe|supply_probe|all");
  const std::filesystem::path out(argv[1]); const std::string exp(argv[2]);
  if(exp!="all"&&exp!="motion"&&exp!="load_probe"&&exp!="supply_probe") throw std::invalid_argument("unsupported experiment");
  if(std::filesystem::exists(out)&&(!std::filesystem::is_directory(out)||!std::filesystem::is_empty(out))) throw std::runtime_error("output exists and is nonempty");
  auto scenarios=ehss::dataset::classification_scenarios(1.2,0.01);
  scenarios.erase(std::remove_if(scenarios.begin(),scenarios.end(),[&](const auto& s){return (s.split!="train"&&s.split!="val")||(exp!="all"&&s.experiment_id!=exp);}),scenarios.end());
  std::set<std::string> ids; std::set<std::uint64_t> seeds;
  for(const auto& s:scenarios) if(s.task_id!="step"||!ids.insert(s.scenario_id).second||!seeds.insert(s.seed).second) throw std::runtime_error("unexpected scenario or duplicate seed; inspect source");
  const std::size_t expected=exp=="all"?360:120;
  if(scenarios.size()!=expected) throw std::runtime_error("unexpected roster");
  const auto r=ehss::dataset::generate(scenarios,out);
  std::cout<<"scenarios="<<r.scenario_count<<" samples="<<r.sample_count<<" finite="<<r.finite<<"\n";
  return r.finite&&r.scenario_count==expected?0:2;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
