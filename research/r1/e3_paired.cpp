// R1 E3: paired simulated test-rig excitation, not LIVE.
#include "ehss/dataset.hpp"
#include <algorithm>
#include <array>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
namespace {
struct Profile {double mass,inductance,displacement,pipe;const char* role;};
constexpr std::array<Profile,12> profiles{{
{.96,.98,1.02,1.04,"train"},{.98,1.04,.96,1.02,"cal"},
{1.02,.96,1.04,.98,"train"},{1.04,1.02,.98,.96,"val"},
{.96,1.02,1.04,.98,"train"},{.98,.96,1.02,1.04,"cal"},
{1.02,1.04,.98,.96,"train"},{1.04,.98,.96,1.02,"val"},
{.96,1.04,.98,1.02,"train"},{.98,1.02,1.04,.96,"cal"},
{1.02,.98,.96,1.04,"train"},{1.04,.96,1.02,.98,"val"}
}};
}
int main(int argc,char**argv){
 try{
  if(argc!=3) throw std::invalid_argument("usage: e3_paired OUTPUT GROUP");
  std::size_t pos=0;std::string arg=argv[2];int g=std::stoi(arg,&pos);
  if(pos!=arg.size()||g<0||g>=12) throw std::invalid_argument("group");
  const auto f=profiles.at(g); const std::filesystem::path root(argv[1]);
  if(std::filesystem::exists(root)&&(!std::filesystem::is_directory(root)||!std::filesystem::is_empty(root))) throw std::runtime_error("output not empty");
  std::ostringstream gs;gs<<"e"<<std::setw(2)<<std::setfill('0')<<g;std::string group=gs.str();
  std::vector<ehss::dataset::Scenario> ss;
  const auto old=ehss::dataset::classification_scenarios(1.2,0.01);
  unsigned ordinal=0;
  for(const auto& s0:old){
   const std::string suffix="_e_motion_train_r0";const auto& id=s0.scenario_id;
   if(s0.split!="train"||s0.experiment_id!="motion"||id.size()<suffix.size()||id.substr(id.size()-suffix.size())!=suffix)continue;
   std::string base=id.substr(0,id.size()-suffix.size());
   if(base!="normal"&&base.rfind("filter_blockage_s",0)!=0&&base.rfind("supply_pipe_blockage_s",0)!=0&&base.rfind("valve_internal_leakage_s",0)!=0)continue;
   for(int r=0;r<(base=="normal"?3:1);++r,++ordinal){
    for(const std::string action:{"passive","load","supply"}){
     auto s=s0;
     s.scenario_id=group+"__"+base+"__r"+std::to_string(r)+"__"+action;
     s.split=f.role;s.parameter_profile="r1_e3_"+group;s.seed=8000000ull+1000ull*g+ordinal;
     s.parameters.actuator.mass_kg*=f.mass;s.parameters.valve_actuator.coil_inductance_h*=f.inductance;
     s.parameters.pump_station.displacement_m3_per_rev*=f.displacement;s.parameters.supply_pipe.length_m*=f.pipe;
     s.parameters.load_step_time_s=2.2;s.parameters.supply_step_time_s=2.2;
     if(action=="load"){s.parameters.load_step_time_s=.8;s.parameters.load_after_n=1000.;}
     if(action=="supply"){s.parameters.supply_step_time_s=.8;s.parameters.supply_after_absolute_pa=11.1e6;}
     ss.push_back(std::move(s));
    }
   }
  }
  if(ordinal!=12||ss.size()!=36)throw std::runtime_error("roster");
  const auto result=ehss::dataset::generate(ss,root);
  std::ofstream p(root/"parameter_group.csv");const auto&q=ss.front().parameters;
  p<<std::setprecision(17)<<"group,role,mass_scale,inductance_scale,displacement_scale,pipe_scale,mass_kg,coil_inductance_h,pump_displacement_m3_per_rev,supply_pipe_length_m\n";
  p<<group<<','<<f.role<<','<<f.mass<<','<<f.inductance<<','<<f.displacement<<','<<f.pipe<<','<<q.actuator.mass_kg<<','<<q.valve_actuator.coil_inductance_h<<','<<q.pump_station.displacement_m3_per_rev<<','<<q.supply_pipe.length_m<<'\n';
  p.close();if(!p)throw std::runtime_error("parameter audit output");
  std::cout<<group<<" cases="<<ordinal<<" trajectories="<<result.scenario_count<<" ticks="<<result.sample_count<<" finite="<<result.finite<<"\n";
  return result.finite&&result.scenario_count==36&&result.sample_count==4356?0:2;
 }catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}
}
