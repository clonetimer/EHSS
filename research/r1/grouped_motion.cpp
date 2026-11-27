// R1-CHG-002: new grouped exploratory cohort, no original TEST roles.
#include "ehss/dataset.hpp"
#include <algorithm>
#include <array>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
namespace {
struct Profile {double mass, inductance, displacement, pipe; const char* role;};
// Pre-specified deterministic +/-5% local sensitivity design, not calibrated tolerances.
constexpr std::array<Profile,12> profiles{{
 {0.95,0.97,1.03,1.05,"train"},
 {0.97,1.05,0.95,1.01,"cal"},
 {0.99,0.95,1.01,0.97,"train"},
 {1.01,1.03,0.97,0.95,"val"},
 {1.03,1.01,1.05,0.99,"train"},
 {1.05,0.99,0.99,1.03,"cal"},
 {0.95,1.03,0.99,1.01,"train"},
 {0.97,0.99,1.05,0.95,"val"},
 {0.99,1.05,0.97,1.03,"train"},
 {1.01,0.97,1.01,0.99,"cal"},
 {1.03,0.95,0.95,1.05,"train"},
 {1.05,1.01,1.03,0.97,"val"}
}};
}
int main(int argc,char** argv) {
 try {
  if(argc!=3) throw std::invalid_argument("usage: grouped_motion OUTPUT GROUP_0_TO_11");
  std::string arg=argv[2]; std::size_t pos=0;
  int g=std::stoi(arg,&pos); if(pos!=arg.size()||g<0||g>=12) throw std::invalid_argument("invalid group");
  const auto& f=profiles.at(static_cast<std::size_t>(g));
  const auto root=std::filesystem::path(argv[1]);
  if(std::filesystem::exists(root)&&(!std::filesystem::is_directory(root)||!std::filesystem::is_empty(root))) throw std::runtime_error("nonempty output");
  std::ostringstream p; p<<"g"<<std::setw(2)<<std::setfill('0')<<g; const std::string group=p.str();
  const auto old=ehss::dataset::classification_scenarios(1.2,0.01);
  std::vector<ehss::dataset::Scenario> ss;
  for(const auto& original:old) {
   const std::string suffix="_e_motion_train_r0";
   const auto& id=original.scenario_id;
   if(original.split!="train"||original.experiment_id!="motion"||id.size()<suffix.size()||id.substr(id.size()-suffix.size())!=suffix) continue;
   if(original.task_id!="step") throw std::runtime_error("unexpected task");
   const auto base=id.substr(0,id.size()-suffix.size());
   const int repeats=base=="normal"?6:1;
   for(int r=0;r<repeats;++r) {
    auto s=original;
    s.scenario_id=group+"__"+base+"__r"+std::to_string(r);
    s.split=f.role; s.parameter_profile="r1_chg002_"+group;
    s.seed=7000000ull+1000ull*static_cast<unsigned>(g)+ss.size();
    s.parameters.actuator.mass_kg*=f.mass;
    s.parameters.valve_actuator.coil_inductance_h*=f.inductance;
    s.parameters.pump_station.displacement_m3_per_rev*=f.displacement;
    s.parameters.supply_pipe.length_m*=f.pipe;
    ss.push_back(std::move(s));
   }
  }
  std::set<std::string> ids; std::set<std::uint64_t> seeds;
  for(const auto& s:ss) if(!ids.insert(s.scenario_id).second||!seeds.insert(s.seed).second) throw std::runtime_error("duplicate roster");
  if(ss.size()!=45||std::count_if(ss.begin(),ss.end(),[](const auto& s){return s.faults.empty();})!=6) throw std::runtime_error("wrong roster");
  const auto result=ehss::dataset::generate(ss,root);
  std::ofstream m(root/"parameter_group.csv");
  const auto& q=ss.front().parameters;
  m<<std::setprecision(17)<<"group,role,mass_scale,inductance_scale,displacement_scale,pipe_scale,mass_kg,coil_inductance_h,pump_displacement_m3_per_rev,supply_pipe_length_m\n";
  m<<group<<','<<f.role<<','<<f.mass<<','<<f.inductance<<','<<f.displacement<<','<<f.pipe<<','<<q.actuator.mass_kg<<','<<q.valve_actuator.coil_inductance_h<<','<<q.pump_station.displacement_m3_per_rev<<','<<q.supply_pipe.length_m<<'\n';
  m.close(); if(!m) throw std::runtime_error("group evidence write failed");
  std::cout<<group<<" role="<<f.role<<" scenarios="<<result.scenario_count<<" samples="<<result.sample_count<<" finite="<<result.finite<<"\n";
  return result.finite&&result.scenario_count==45&&result.sample_count==5445?0:2;
 }catch(const std::exception& e){std::cerr<<e.what()<<"\n";return 1;}
}
